"""Local llama.cpp engine manager for Doki Doki AI Edition.

This module is standalone: it starts the bundled llama-server binary, loads a
GGUF model, downloads models on demand and talks to the server over HTTP on
localhost. No Ollama installation or external Python package is required.
"""

import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

BUNDLED_MODEL = "Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"
DEFAULT_CONTEXT = 4096
DEFAULT_THREADS = 0
LOCAL_ALIAS = "local"

# Sizes and SHA-256 values are from the Hugging Face repositories (2026-12).
MODEL_CATALOG = [
    {
        "id": "qwen25_7b",
        "name": "Qwen2.5 7B Instruct (Q4_K_M)",
        "filename": "Qwen2.5-7B-Instruct-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF/resolve/main/Qwen2.5-7B-Instruct-Q4_K_M.gguf?download=true",
        "size": 4683074240,
        "sha256": "65b8fcd92af6b4fefa935c625d1ac27ea29dcb6ee14589c55a8f115ceaaa1423",
        "note": "Recommended. Best balance of reply quality and memory use. Needs about 6 GB free RAM.",
    },
    {
        "id": "llama31_8b",
        "name": "Llama 3.1 8B Instruct (Q4_K_M)",
        "filename": "Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF/resolve/main/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf?download=true",
        "size": 4920739232,
        "sha256": "7b064f5842bf9532c91456deda288a1b672397a54fa729aa665952863033557c",
        "note": "Great roleplay quality. Slightly larger and slower than Qwen 7B. Needs about 6 GB free RAM.",
    },
    {
        "id": "qwen25_1_5b",
        "name": "Qwen2.5 1.5B Instruct (Q4_K_M)",
        "filename": "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/Qwen2.5-1.5B-Instruct-Q4_K_M.gguf?download=true",
        "size": 986048768,
        "sha256": "1adf0b11065d8ad2e8123ea110d1ec956dab4ab038eab665614adba04b6c3370",
        "note": "Fast and small. Good for low-end computers, but weaker at roleplay format than 7B/8B.",
    },
    {
        "id": "qwen25_0_5b",
        "name": "Qwen2.5 0.5B Instruct (Q4_K_M, bundled starter)",
        "filename": BUNDLED_MODEL,
        "url": "https://huggingface.co/bartowski/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf?download=true",
        "size": 397808192,
        "sha256": "6eb923e7d26e9cea28811e1a8e852009b21242fb157b26149d3b188f3a8c8653",
        "note": "Tiny starter model included with the game. It works offline, but use 7B or 8B for much better replies.",
    },
]


class LocalAIError(Exception):
    """A problem with the local engine, a model or a request."""


def _format_bytes(value):
    value = float(max(0, value or 0))
    if value >= 1024 ** 3:
        return "%.2f GB" % (value / (1024 ** 3))
    if value >= 1024 ** 2:
        return "%.1f MB" % (value / (1024 ** 2))
    if value >= 1024:
        return "%.0f KB" % (value / 1024)
    return "%d B" % int(value)


def _find_free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
    finally:
        sock.close()


def _read_tail(path, max_lines=12):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 8192))
            text = f.read().decode("utf-8", "replace")
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return lines[-max_lines:]
    except OSError:
        return []


def _error_line(lines):
    for line in reversed(lines):
        low = line.lower()
        if "error" in low or "failed" in low or "unable" in low:
            return line[-350:]
    return lines[-1][-350:] if lines else ""


class LocalAI:
    def __init__(self, base_dir):
        self.base_dir = os.path.abspath(base_dir)
        self.models_dir = os.path.join(self.base_dir, "models")
        self.engine_root = os.path.join(self.base_dir, "engine", "llama")
        self.logs_dir = os.path.join(self.base_dir, "logs")
        self.log_path = os.path.join(self.logs_dir, "llama-server.log")
        self.state_path = os.path.join(self.base_dir, "engine_state.json")

        self._control_lock = threading.RLock()
        self._download_lock = threading.Lock()
        self._process = None
        self._port = None
        self._server_key = None
        self._status = "Engine not started."
        self._stopping = False
        self._using_gpu = False
        self._gpu_cache_key = None
        self._gpu_cache_value = []

        self._download_thread = None
        self._download_error = None
        self._last_downloaded_model = None
        self._download_state = {
            "active": False,
            "model_id": "",
            "name": "",
            "percent": 0.0,
            "downloaded": 0,
            "total": 0,
        }

        self._cleanup_stale_server()

    # ------------------------------------------------------------------ paths
    def engine_dir(self):
        if os.name == "nt":
            return os.path.join(self.engine_root, "windows")
        return os.path.join(self.engine_root, "linux")

    def engine_binary(self):
        name = "llama-server.exe" if os.name == "nt" else "llama-server"
        return os.path.join(self.engine_dir(), name)

    def catalog(self):
        entries = []
        for entry in MODEL_CATALOG:
            item = dict(entry)
            item["size_text"] = _format_bytes(entry.get("size", 0))
            item["installed"] = self.is_installed(entry)
            entries.append(item)
        return entries

    def catalog_entry(self, model_id):
        for entry in MODEL_CATALOG:
            if entry["id"] == model_id:
                return dict(entry)
        return None

    def model_path(self, model_ref):
        """Resolve a model filename, absolute path or empty reference."""
        if not model_ref:
            return ""
        model_ref = str(model_ref)
        if os.path.isabs(model_ref):
            return model_ref if os.path.isfile(model_ref) else ""
        candidate = os.path.join(self.models_dir, model_ref)
        if os.path.isfile(candidate):
            return candidate
        candidate = os.path.join(self.models_dir, os.path.basename(model_ref))
        if os.path.isfile(candidate):
            return candidate
        return ""

    def default_model(self):
        """Pick a sensible installed model. Prefer the bundled starter."""
        bundled = os.path.join(self.models_dir, BUNDLED_MODEL)
        if os.path.isfile(bundled):
            return BUNDLED_MODEL
        for entry in MODEL_CATALOG:
            path = os.path.join(self.models_dir, entry["filename"])
            if os.path.isfile(path):
                return entry["filename"]
        models = self.list_models()
        return models[0]["ref"] if models else ""

    def list_models(self):
        """List every complete .gguf file in the models folder."""
        entries = []
        by_filename = {e["filename"]: e for e in MODEL_CATALOG}
        if not os.path.isdir(self.models_dir):
            return entries
        for filename in sorted(os.listdir(self.models_dir), key=lambda s: s.lower()):
            if not filename.lower().endswith(".gguf"):
                continue
            path = os.path.join(self.models_dir, filename)
            if not os.path.isfile(path):
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            entry = by_filename.get(filename)
            if entry:
                display = entry["name"]
                note = entry["note"]
                catalog_id = entry["id"]
            else:
                display = filename[:-5].replace("_", " ").replace("-", " ")
                note = "Custom model file from the models folder."
                catalog_id = None
            entries.append({
                "ref": filename,
                "filename": filename,
                "path": path,
                "display": display,
                "label": "%s (%s)" % (display, _format_bytes(size)),
                "size": size,
                "size_text": _format_bytes(size),
                "note": note,
                "catalog_id": catalog_id,
                "bundled": filename == BUNDLED_MODEL,
                "selected": False,
            })
        return entries

    def is_installed(self, entry):
        path = os.path.join(self.models_dir, entry["filename"])
        if not os.path.isfile(path):
            return False
        try:
            return os.path.getsize(path) == entry["size"]
        except OSError:
            return False

    # --------------------------------------------------------------- download
    def _ssl_context(self):
        """Trust the bundled CA bundle, then the system store."""
        context = ssl.create_default_context()
        candidates = [
            os.path.join(self.base_dir, "game", "assets", "cacert.pem"),
            os.path.join(self.base_dir, "assets", "cacert.pem"),
        ]
        for path in candidates:
            if os.path.isfile(path):
                try:
                    context.load_verify_locations(cafile=path)
                    break
                except Exception:
                    pass
        return context

    def start_download(self, model_id):
        entry = self.catalog_entry(model_id)
        if not entry:
            return False, "Unknown model: %s" % model_id
        target = os.path.join(self.models_dir, entry["filename"])
        expected = entry.get("size") or 0
        if os.path.isfile(target):
            try:
                if not expected or os.path.getsize(target) == expected:
                    self._last_downloaded_model = entry["filename"]
                    self._download_error = None
                    return False, "%s is already installed." % entry["name"]
            except OSError:
                pass

        with self._download_lock:
            if self._download_thread is not None and self._download_thread.is_alive():
                return False, "A model download is already running."
            os.makedirs(self.models_dir, exist_ok=True)
            self._download_error = None
            self._last_downloaded_model = None
            self._download_state = {
                "active": True,
                "model_id": model_id,
                "name": entry["name"],
                "percent": 0.0,
                "downloaded": 0,
                "total": expected,
                "speed": 0.0,
            }
            self._download_thread = threading.Thread(
                target=self._download_worker, args=(entry,), daemon=True
            )
            self._download_thread.start()
        return True, ""

    def _download_worker(self, entry):
        target = os.path.join(self.models_dir, entry["filename"])
        part = target + ".part"
        expected = int(entry.get("size") or 0)
        last_error = None
        try:
            existing = os.path.getsize(part) if os.path.isfile(part) else 0
            if existing and expected and existing >= expected:
                os.replace(part, target)
                self._finish_download(entry["filename"])
                return
            if existing and expected and existing > expected:
                os.remove(part)
                existing = 0

            headers = {"User-Agent": "DDLC-AI/1.0 (llama.cpp local engine)"}
            if existing:
                headers["Range"] = "bytes=%d-" % existing
            ssl_context = self._ssl_context()
            request = urllib.request.Request(entry["url"], headers=headers)
            try:
                response = urllib.request.urlopen(request, timeout=60, context=ssl_context)
            except urllib.error.HTTPError as exc:
                if exc.code == 416 and existing and expected and existing >= expected:
                    os.replace(part, target)
                    self._finish_download(entry["filename"])
                    return
                if existing:
                    # A stale partial file can cause this. Restart from zero.
                    try:
                        os.remove(part)
                    except OSError:
                        pass
                    existing = 0
                    fresh_request = urllib.request.Request(
                        entry["url"], headers={"User-Agent": headers["User-Agent"]}
                    )
                    response = urllib.request.urlopen(fresh_request, timeout=60, context=ssl_context)
                else:
                    raise

            status = getattr(response, "status", 200)
            if existing and status != 206:
                # Server ignored Range and sent the whole file.
                existing = 0
                mode = "wb"
            else:
                mode = "ab" if existing else "wb"

            content_length = response.headers.get("Content-Length")
            if expected:
                total = expected
            elif content_length:
                total = existing + int(content_length)
            else:
                total = 0

            received = existing
            started = time.time()
            started_received = received
            self._download_state.update({
                "downloaded": received,
                "total": total,
                "percent": (100.0 * received / total) if total else 0.0,
                "speed": 0.0,
            })

            with open(part, mode) as out:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    received += len(chunk)
                    elapsed = max(0.001, time.time() - started)
                    speed = (received - started_received) / elapsed
                    self._download_state.update({
                        "downloaded": received,
                        "percent": (100.0 * received / total) if total else 0.0,
                        "speed": speed,
                    })
            try:
                response.close()
            except Exception:
                pass

            final_size = os.path.getsize(part)
            if expected and final_size != expected:
                raise LocalAIError(
                    "Download stopped at %s of %s. Try again to resume."
                    % (_format_bytes(final_size), _format_bytes(expected))
                )
            os.replace(part, target)
            self._finish_download(entry["filename"])
        except Exception as exc:  # keep the partial file for resume
            last_error = str(exc) or exc.__class__.__name__
            self._download_error = last_error
            self._download_state["active"] = False

    def _finish_download(self, filename):
        self._last_downloaded_model = filename
        self._download_error = None
        self._download_state["active"] = False
        self._download_state["percent"] = 100.0
        if self._download_state.get("total"):
            self._download_state["downloaded"] = self._download_state["total"]

    def is_downloading(self):
        with self._download_lock:
            return bool(self._download_thread is not None and self._download_thread.is_alive())

    @property
    def download_error(self):
        return self._download_error

    @property
    def last_downloaded_model(self):
        return self._last_downloaded_model

    def download_status_text(self):
        state = dict(self._download_state)
        if state.get("active"):
            text = "Downloading %s: %.0f%%" % (state.get("name", "model"), state.get("percent", 0.0))
            if state.get("total"):
                text += " (%s / %s)" % (
                    _format_bytes(state.get("downloaded", 0)),
                    _format_bytes(state.get("total", 0)),
                )
            if state.get("speed"):
                text += " - %s/s" % _format_bytes(state["speed"])
            return text
        if self._download_error:
            return "Download failed: %s" % self._download_error
        if self._last_downloaded_model:
            return "Download complete."
        return ""

    def delete_model(self, model_ref):
        path = self.model_path(model_ref)
        if not path:
            return False, "Model file not found."
        models_dir = os.path.abspath(self.models_dir)
        path_abs = os.path.abspath(path)
        if os.path.dirname(path_abs) != models_dir:
            return False, "Only models in the game's models folder can be deleted here."
        # Stop the engine first if it is using this file.
        with self._control_lock:
            if self._server_key and os.path.abspath(self._server_key[0]) == path_abs:
                self._stop_locked()
        try:
            os.remove(path_abs)
        except OSError as exc:
            return False, "Could not delete the model: %s" % exc
        # Do not leave an incomplete .part behind.
        try:
            part = path_abs + ".part"
            if os.path.isfile(part):
                os.remove(part)
        except OSError:
            pass
        return True, "Deleted %s." % os.path.basename(path_abs)

    # ----------------------------------------------------------- engine control
    def _cleanup_stale_server(self):
        """Stop a server left behind by a crashed previous game process."""
        if os.name == "nt":
            return
        try:
            with open(self.state_path, "r") as f:
                state = json.load(f)
            old_parent = int(state.get("parent_pid", 0))
            old_server = int(state.get("server_pid", 0))
        except Exception:
            return
        if not old_parent or not old_server or old_parent == os.getpid():
            return
        try:
            os.kill(old_parent, 0)
            return  # Previous game is still running; do not touch its server.
        except OSError:
            pass
        try:
            os.kill(old_server, 15)
        except OSError:
            pass
        try:
            os.remove(self.state_path)
        except OSError:
            pass

    def _write_state(self):
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            with open(self.state_path, "w") as f:
                json.dump({
                    "parent_pid": os.getpid(),
                    "server_pid": self._process.pid if self._process else 0,
                    "port": self._port or 0,
                    "model": self._server_key[0] if self._server_key else "",
                }, f)
        except OSError:
            pass

    def _remove_state(self):
        try:
            os.remove(self.state_path)
        except OSError:
            pass

    def _health_ok(self, port):
        if not port:
            return False
        try:
            with urllib.request.urlopen(
                "http://127.0.0.1:%d/health" % port, timeout=2
            ) as response:
                if getattr(response, "status", 200) != 200:
                    return False
                data = response.read().decode("utf-8", "replace")
                try:
                    return json.loads(data).get("status", "ok") == "ok"
                except ValueError:
                    return True
        except Exception:
            return False

    def _stop_locked(self):
        proc = self._process
        self._process = None
        self._port = None
        self._server_key = None
        self._using_gpu = False
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=3)
                except Exception:
                    pass
        self._remove_state()

    def stop(self):
        with self._control_lock:
            self._stop_locked()
            self._status = "Engine stopped."

    def shutdown(self):
        try:
            with self._control_lock:
                self._stop_locked()
                self._status = "Engine stopped."
        except Exception:
            pass

    def status_text(self):
        return self._status

    def is_ready(self):
        return (
            self._process is not None
            and self._process.poll() is None
            and self._port is not None
            and self._health_ok(self._port)
        )

    def _normalise_threads(self, threads):
        if threads in (None, "", "auto", "Auto", 0, "0"):
            return None
        try:
            value = int(threads)
        except (TypeError, ValueError):
            return None
        if value <= 0:
            return None
        return max(1, min(128, value))

    def _base_env(self, binary):
        env = os.environ.copy()
        engine_dir = os.path.dirname(binary)
        if os.name != "nt":
            old_path = env.get("LD_LIBRARY_PATH", "")
            env["LD_LIBRARY_PATH"] = engine_dir + ((":" + old_path) if old_path else "")
        return env

    def _gpu_devices(self, binary):
        """Return the GPU devices that the engine can see. Empty means CPU only."""
        try:
            key = (binary, os.path.getmtime(binary))
        except OSError:
            key = (binary, 0)
        if self._gpu_cache_key == key:
            return list(self._gpu_cache_value)

        devices = []
        try:
            kwargs = {
                "cwd": os.path.dirname(binary),
                "env": self._base_env(binary),
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "timeout": 20,
            }
            if os.name == "nt":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            completed = subprocess.run([binary, "--list-devices"], **kwargs)
            text = completed.stdout.decode("utf-8", "replace")
            in_list = False
            for raw in text.splitlines():
                line = raw.strip()
                if line.lower().startswith("available devices"):
                    in_list = True
                    continue
                if not in_list:
                    continue
                if not line:
                    break
                if not raw.startswith((" ", "\t")):
                    break
                if line.lower() in ("(none)", "none"):
                    continue
                if ":" in line:
                    devices.append(line)
        except Exception:
            devices = []

        self._gpu_cache_key = key
        self._gpu_cache_value = devices
        return list(devices)

    def device_info(self):
        """Return the GPU devices found and whether the engine used one."""
        return {
            "devices": list(self._gpu_cache_value),
            "using_gpu": bool(self._using_gpu),
        }

    def ensure_running(self, model_ref=None, context_window=DEFAULT_CONTEXT,
                       threads=None, timeout=600):
        with self._control_lock:
            return self._ensure_locked(model_ref, context_window, threads, timeout)

    def _ensure_locked(self, model_ref, context_window, threads, timeout):
        path = self.model_path(model_ref)
        if not path:
            if model_ref:
                message = (
                    "The selected model could not be found: %s. "
                    "Open Settings > AI Models and select or download a model."
                    % model_ref
                )
            else:
                self._status = "No model installed. Open Settings > AI Models."
                raise LocalAIError(
                    "No AI model is installed yet. Open Settings > AI Models "
                    "and download or select a model."
                )
            self._status = "Model file missing."
            raise LocalAIError(message)

        binary = self.engine_binary()
        if not os.path.isfile(binary):
            self._status = "Engine binary missing."
            raise LocalAIError(
                "The bundled llama.cpp engine is missing: %s" % binary
            )

        try:
            context_window = int(float(context_window))
        except (TypeError, ValueError):
            context_window = DEFAULT_CONTEXT
        context_window = max(512, min(32768, context_window))
        thread_count = self._normalise_threads(threads)

        try:
            stat = os.stat(path)
            signature = (os.path.abspath(path), stat.st_size, int(stat.st_mtime), context_window, thread_count)
        except OSError:
            signature = (os.path.abspath(path), 0, 0, context_window, thread_count)

        if self._process is not None and self._process.poll() is not None:
            self._process = None
            self._port = None
            self._server_key = None
            self._remove_state()

        if self._process is not None and self._server_key == signature:
            if self._health_ok(self._port):
                self._status = "Ready: %s" % os.path.basename(path)
                return self._port
            # It is alive but not healthy yet; wait for it below.
        elif self._process is not None:
            self._stop_locked()

        devices = self._gpu_devices(binary)
        # Try the GPU first when one is present. If it fails, retry on the CPU.
        attempts = [True, False] if devices else [False]
        engine_dir = os.path.dirname(binary)
        env = self._base_env(binary)
        last_failure = ""

        for use_gpu in attempts:
            port = _find_free_port()
            os.makedirs(self.logs_dir, exist_ok=True)
            cmd = [
                binary,
                "-m", path,
                "--host", "127.0.0.1",
                "--port", str(port),
                "-c", str(context_window),
                "--parallel", "1",
                "--jinja",
                "--no-webui",
                "--reasoning", "off",
                "--alias", LOCAL_ALIAS,
            ]
            if thread_count:
                cmd.extend(["-t", str(thread_count)])
            if use_gpu:
                # Let llama.cpp offload as many layers as fit in VRAM.
                # The layers that do not fit stay on the CPU automatically.
                cmd.extend(["-ngl", "auto", "--fit", "on"])
            else:
                cmd.extend(["-ngl", "0"])

            self._status = "Loading %s (%s)..." % (
                os.path.basename(path), "GPU" if use_gpu else "CPU"
            )
            try:
                log_handle = open(self.log_path, "ab", buffering=0)
            except OSError as exc:
                self._status = "Cannot write log file."
                raise LocalAIError("Cannot open the engine log file: %s" % exc)

            popen_kwargs = {
                "cwd": engine_dir,
                "env": env,
                "stdin": subprocess.DEVNULL,
                "stdout": log_handle,
                "stderr": subprocess.STDOUT,
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

            try:
                timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
                with open(self.log_path, "ab") as header:
                    header.write((
                        "\n===== %s starting llama-server (%s) =====\n"
                        % (timestamp, "GPU" if use_gpu else "CPU")
                    ).encode())
                self._process = subprocess.Popen(cmd, **popen_kwargs)
            except OSError as exc:
                self._status = "Engine failed to start."
                raise LocalAIError("Could not start the AI engine: %s" % exc)
            finally:
                try:
                    log_handle.close()
                except Exception:
                    pass

            self._port = port
            self._server_key = signature
            self._using_gpu = bool(use_gpu)
            self._write_state()

            deadline = time.time() + float(timeout)
            while time.time() < deadline:
                if self._process.poll() is not None:
                    tail = _read_tail(self.log_path, 20)
                    detail = _error_line(tail)
                    self._process = None
                    self._port = None
                    self._server_key = None
                    self._using_gpu = False
                    self._remove_state()
                    self._status = "Engine failed to load the model."
                    last_failure = (
                        "The AI engine stopped while loading %s. See logs/llama-server.log for details."
                        % os.path.basename(path)
                    )
                    if detail:
                        last_failure += " Last error: " + detail
                    break
                if self._health_ok(port):
                    self._status = "Ready: %s (%s)" % (
                        os.path.basename(path), "GPU" if self._using_gpu else "CPU"
                    )
                    return port
                time.sleep(0.25)
            else:
                self._stop_locked()
                self._status = "Engine start timed out."
                last_failure = (
                    "The AI engine did not finish loading the model in time. "
                    "The model may be too large for this computer."
                )
                break

            if use_gpu and len(attempts) > 1:
                try:
                    with open(self.log_path, "ab") as marker:
                        marker.write(b"\n===== GPU start failed; retrying on CPU =====\n")
                except OSError:
                    pass

        raise LocalAIError(last_failure or "The AI engine could not start.")

    def start_async(self, model_ref=None, context_window=DEFAULT_CONTEXT, threads=None):
        def worker():
            try:
                self.ensure_running(model_ref, context_window, threads)
            except LocalAIError:
                pass
        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return thread

    def restart_async(self, model_ref=None, context_window=DEFAULT_CONTEXT, threads=None):
        def worker():
            with self._control_lock:
                self._stop_locked()
                try:
                    self._ensure_locked(model_ref, context_window, threads, 600)
                except LocalAIError:
                    pass
        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return thread

    # ------------------------------------------------------------------- chat
    def chat(self, messages, temperature=0.6, seed=None, max_tokens=220,
             model_ref=None, context_window=DEFAULT_CONTEXT, threads=None,
             timeout=900):
        """Run one chat completion. Returns {'ok': True, 'content': ...}
        or {'ok': False, 'error': '...'}."""
        try:
            port = self.ensure_running(model_ref, context_window, threads)
        except LocalAIError as exc:
            return {"ok": False, "error": str(exc)}

        try:
            temperature = float(temperature)
        except (TypeError, ValueError):
            temperature = 0.6
        temperature = max(0.0, min(2.0, temperature))
        try:
            max_tokens = int(float(max_tokens))
        except (TypeError, ValueError):
            max_tokens = 220
        max_tokens = max(16, min(4096, max_tokens))
        if seed is None:
            seed = int(time.time() * 1000) & 0x7FFFFFFF
        seed = int(seed) & 0x7FFFFFFF

        payload = {
            "model": LOCAL_ALIAS,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "seed": seed,
            "stop": ["[END]"],
            "stream": False,
        }
        request = urllib.request.Request(
            "http://127.0.0.1:%d/v1/chat/completions" % port,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=float(timeout)) as response:
                data = json.loads(response.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")
            except Exception:
                pass
            message = body
            try:
                parsed = json.loads(body)
                err = parsed.get("error", parsed)
                if isinstance(err, dict):
                    message = err.get("message") or err
                else:
                    message = err
            except Exception:
                pass
            return {
                "ok": False,
                "error": "The AI engine returned an error (HTTP %s): %s"
                % (exc.code, str(message)[:500]),
            }
        except Exception as exc:
            self._status = "Engine not responding."
            return {
                "ok": False,
                "error": "The AI engine stopped responding: %s. See logs/llama-server.log."
                % exc,
            }

        try:
            content = data["choices"][0]["message"].get("content")
        except (KeyError, IndexError, TypeError):
            content = None
        if content is None:
            content = ""
        return {"ok": True, "content": content}


_engine = None
_engine_lock = threading.Lock()


def configure(base_dir):
    """Return the singleton LocalAI instance for this game directory."""
    global _engine
    base_dir = os.path.abspath(base_dir)
    with _engine_lock:
        if _engine is None or _engine.base_dir != base_dir:
            if _engine is not None:
                _engine.shutdown()
            _engine = LocalAI(base_dir)
        return _engine

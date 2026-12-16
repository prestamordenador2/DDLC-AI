# Doki Doki AI Edition - Standalone Build

This folder is a complete, ready-to-run copy of **DDAE 1.3.1** merged with
**DDLC 1.1.1**. It includes its own local AI engine. You do **not** need to
install Ollama, Python, a browser extension, or any other app.

## Run the game

- **Windows:** double-click `DDAE.exe` in this folder.
- **Linux:** open a terminal in this folder and run `./DDAE.sh`.
  If needed, make the bundled engine executable first:
  `chmod +x engine/llama/linux/llama-server DDAE.sh`

The game works offline after a model is installed. An internet connection is
only needed to download a larger model from inside the game.

## What is included

- The full merged DDLC 1.1.1 + DDAE 1.3.1 game folder.
- Bundled llama.cpp engine (build `b13345`, CPU + Vulkan GPU):
  - `engine/llama/linux/llama-server` with `libggml-vulkan.so`
  - `engine/llama/windows/llama-server.exe` with its DLLs and `ggml-vulkan.dll`
- A small starter model that runs offline immediately:
  `models/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf`

The game starts the engine automatically when the main menu opens, picks a free
localhost port, and stops the engine when the game quits.

### GPU and CPU

At start, the engine checks for a Vulkan GPU. If it finds one, it offloads as many
model layers as fit in GPU memory. The other layers run on the CPU. You do not
need to set anything. If the GPU fails to start or the GPU does not fit the model,
the engine retries on the CPU. The AI Config screen shows `GPU` or `CPU` in the
Engine status line.

Vulkan comes with normal GPU drivers on Windows. On Linux, install the Vulkan
driver package from your distribution (for example `mesa-vulkan-drivers` for AMD
or Intel, or the NVIDIA driver package). Without Vulkan, the engine uses the CPU.

## Models

Open **Settings > AI Models** from the main menu:

- **Installed Models** shows every `.gguf` file in the `models` folder.
  Click a model to select it. The engine reloads with that model.
- **Download Models** downloads and selects a model for you:
  - **Qwen2.5 7B Instruct (Q4_K_M)** - recommended, about 4.4 GB.
  - **Llama 3.1 8B Instruct (Q4_K_M)** - about 4.6 GB.
  - **Qwen2.5 1.5B Instruct (Q4_K_M)** - fast, about 0.9 GB.
  - **Qwen2.5 0.5B Instruct (Q4_K_M)** - tiny starter, about 0.4 GB.

A 7B or 8B model needs about **6 GB of free RAM** and about 5 GB of disk space.
Downloads use Hugging Face. A broken download keeps its `.part` file and resumes
when you try again. The included `game/assets/cacert.pem` lets downloads work
even when the game's Python cannot find the system certificates.

### Use your own model

Copy any `.gguf` chat/instruct model file into the `models` folder, then open
**Settings > AI Models** again. It appears in **Installed Models**. The engine
uses the chat template stored in the GGUF file (`--jinja`).

## AI settings

Open **Settings > Model Config**:

- **Context Window** - how much chat the model remembers. Default `4096`.
  Range `512-32768`. Larger values use more RAM. Changing it reloads the engine.
- **Temperature** - creativity. Default `0.6`. Range `0.0-2.0`.
- **Max Reply Length** - maximum tokens per reply. Default `220`. Range `16-4096`.
- **Seed** - a number for repeatable replies, or `random`. Default `random`.
- **CPU Threads** - number of CPU threads for the CPU part of the engine, or `Auto`.
  Changing it reloads the engine.
- **Restart Engine** - reloads the current model and settings.
- **Use Default Settings** - resets the five tuning values above.

7B and 8B models work on CPU only, but replies are much slower on CPU than on a
GPU. If replies are too slow, lower the context window to `2048`, lower Max Reply
Length, or use the 1.5B model.

## Roleplay breaks character

The game prompts tell the model that the chat is a fictional story and that it must
stay in character. If a reply talks as an AI or refuses the story, the game retries
that reply in character. Small models (0.5B and 1.5B) still break character often.
Use Qwen2.5 7B or Llama 3.1 8B for good roleplay. If one of them still breaks
character, try the other one.

## Logs and problems

- Engine status and errors: `logs/llama-server.log`
- Ren'Py errors: `log.txt` and `traceback.txt` in this folder (when created)
- Engine state while running: `engine_state.json` (removed on a normal quit)

If the engine does not start:

1. Open **Settings > AI Models** and check that a model is selected.
2. On Linux, check that `engine/llama/linux/llama-server` is executable.
3. Read the last lines of `logs/llama-server.log`.
4. If a 7B or 8B model fails to load, the computer may not have enough free RAM.
   Try the 1.5B model or set Context Window to `2048`.

The older `README.html`, `GUIDES.md`, and parts of the original documentation
describe the old Ollama setup. This build does not use Ollama.

## Credits

Original mod by Zeeblo and contributors. DDLC by Team Salvato.
llama.cpp by the ggml-org project.

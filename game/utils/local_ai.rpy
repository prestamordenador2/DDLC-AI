init -20 python:
    import local_ai
    import os

    def GetLocalAI():
        """Return the llama.cpp manager for this game folder."""
        return local_ai.configure(config.basedir)

    def ParseTemperature(value, fallback=0.6):
        text = str(value).strip()
        if not text:
            return fallback
        try:
            # Old DDAE versions stored temperature as one digit (6 meant 0.6).
            if text.isdigit() and len(text) == 1:
                number = float("0." + text)
            else:
                if text.startswith("."):
                    text = "0" + text
                number = float(text)
        except (TypeError, ValueError):
            return fallback
        return max(0.0, min(2.0, number))

    def FormatTemperature(value):
        text = ("%.2f" % float(value)).rstrip("0").rstrip(".")
        return text if text else "0"

    def AIParseIntSetting(value, fallback, low, high):
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            number = fallback
        return max(low, min(high, number))

    def AIThreadSetting():
        text = str(persistent.threads).strip().lower()
        if text in ("", "0", "auto"):
            return None
        try:
            number = int(text)
        except (TypeError, ValueError):
            return None
        if number <= 0:
            return None
        return max(1, min(128, number))

    def AISyncSettings():
        """Validate settings and migrate old Ollama-era values."""
        persistent.temp = FormatTemperature(ParseTemperature(persistent.temp, 0.6))
        persistent.context_window = str(AIParseIntSetting(persistent.context_window, 4096, 512, 32768))
        persistent.max_tokens = str(AIParseIntSetting(persistent.max_tokens, 220, 16, 4096))

        raw_threads = str(persistent.threads).strip().lower()
        if raw_threads in ("", "0", "auto"):
            persistent.threads = ""
        else:
            persistent.threads = str(AIParseIntSetting(raw_threads, 0, 1, 128) or "")

        raw_seed = str(persistent.seed).strip().lower()
        if raw_seed in ("", "random", "none"):
            persistent.seed = "random"
        else:
            try:
                persistent.seed = str(max(0, min(2147483647, int(raw_seed))))
            except (TypeError, ValueError):
                persistent.seed = "random"

        ai = GetLocalAI()
        if not ai.model_path(getattr(persistent, "local_model", "")):
            persistent.local_model = ai.default_model()

    def AISyncStoreVars():
        """Copy persistent AI settings to the store variables used by popups."""
        AISyncSettings()
        store.context_window = persistent.context_window
        store.temp = persistent.temp
        store.seed = persistent.seed
        store.max_tokens = persistent.max_tokens
        store.threads = persistent.threads
        store.engine_status_text = GetLocalAI().status_text()

    def AIStartEngineAsync():
        AISyncSettings()
        model_ref = persistent.local_model
        if not model_ref:
            return
        GetLocalAI().start_async(
            model_ref,
            persistent.context_window,
            AIThreadSetting(),
        )

    def AIRestartEngineAsync():
        AISyncSettings()
        model_ref = persistent.local_model
        if not model_ref:
            return
        GetLocalAI().restart_async(
            model_ref,
            persistent.context_window,
            AIThreadSetting(),
        )

    def AIShutdownEngine():
        try:
            GetLocalAI().shutdown()
        except Exception:
            pass

    def RefreshAIStatus():
        ai = GetLocalAI()
        store.engine_status_text = ai.status_text()
        store.download_progress = ai.download_status_text()

    def SelectLocalModel(model_ref):
        persistent.local_model = model_ref
        renpy.save_persistent()
        AIRestartEngineAsync()
        renpy.show_screen(
            "basic_popup",
            title="Model Selected",
            message="Selected %s. The AI engine is loading it now." % os.path.basename(ai_path_or_ref(model_ref)),
            ok_action=Hide("basic_popup"),
        )

    def ai_path_or_ref(model_ref):
        path = GetLocalAI().model_path(model_ref)
        return path or str(model_ref)

    def DeleteLocalModel(model_ref):
        ok, message = GetLocalAI().delete_model(model_ref)
        if ok and not GetLocalAI().model_path(persistent.local_model):
            persistent.local_model = GetLocalAI().default_model()
            renpy.save_persistent()
            AIRestartEngineAsync()
        renpy.show_screen(
            "basic_popup",
            title="Delete Model",
            message=message,
            ok_action=Hide("basic_popup"),
        )

    def DownloadModelChoice(model_id):
        ok, message = GetLocalAI().start_download(model_id)
        if not ok:
            renpy.show_screen(
                "basic_popup",
                title="Model Download",
                message=message,
                ok_action=Hide("basic_popup"),
            )
            return
        store.dl_choice = model_id
        renpy.jump_out_of_context("download_progress_label")

    if AIShutdownEngine not in config.at_exit_callbacks:
        config.at_exit_callbacks.append(AIShutdownEngine)
    if AIShutdownEngine not in config.quit_callbacks:
        config.quit_callbacks.append(AIShutdownEngine)

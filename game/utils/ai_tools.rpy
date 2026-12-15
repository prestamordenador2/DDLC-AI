init python:
    import random


    class TextModel:
        """Sends a chat request to the bundled llama.cpp engine."""

        def getLLM(self, prompt):
            AISyncSettings()

            seed = None
            raw_seed = str(persistent.seed).strip().lower()
            if raw_seed not in ("", "random", "none"):
                try:
                    seed = int(raw_seed)
                except (TypeError, ValueError):
                    seed = None

            result = GetLocalAI().chat(
                messages=prompt,
                temperature=ParseTemperature(persistent.temp, 0.6),
                seed=seed,
                max_tokens=int(persistent.max_tokens or 220),
                model_ref=persistent.local_model,
                context_window=persistent.context_window,
                threads=persistent.threads or None,
            )

            if not result.get("ok"):
                return False, "<|Error|> " + result.get("error", "Unknown AI engine error.")

            content = result.get("content", "") or ""
            renpy.log("RAW RESPONSE: " + content)

            if "[END]" not in content:
                return content.strip() + " [END]"
            return content.strip()

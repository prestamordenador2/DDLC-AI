label apikey_label:
    return


label custom_chat_model_label:
    "Open Settings > AI Models to select a model. To use your own GGUF model, copy the .gguf file into the models folder inside the game directory."
    return


label custom_backstory_label:
    "Enter your own backstory for this character. You can also navigate to \"game/assets/prompts/prompt_templates.json\" and edit the \"content\" section manually."
    if character_name in Info().getExamplePrompts:
        $ raw_prompt = Info().getExamplePrompts[character_name][0]["content"].split("{{format}}")[0].replace("BACKSTORY", "")
    else:
        $ raw_prompt = Info().getCustomPrompts[character_name][0]["content"].split("{{format}}")[0].replace("BACKSTORY", "")

    $ player_prompt = renpy.input(prompt=" ", default=f"{raw_prompt}", exclude="}{", screen="input_long").strip()

    $ Configs().update_character_backstory(character=character_name, backstory=player_prompt)
    "Successfully changed backstory!"
    return


label setup_model_label:
    menu:
        "Download a recommended model":
            jump download_model_label
        "Tutorial: how the built-in AI works":
            jump tutorial_label
        "Back":
            return


label tutorial_label:
    call screen tutorial_screen
    return


label download_model_label:
    menu:
        "Qwen2.5 7B Instruct - recommended (about 4.4 GB)":
            $ dl_choice = "qwen25_7b"
            jump start_model_download
        "Llama 3.1 8B Instruct (about 4.6 GB)":
            $ dl_choice = "llama31_8b"
            jump start_model_download
        "Qwen2.5 1.5B Instruct - fast (about 0.9 GB)":
            $ dl_choice = "qwen25_1_5b"
            jump start_model_download
        "Qwen2.5 0.5B Instruct - tiny starter (about 0.4 GB)":
            $ dl_choice = "qwen25_0_5b"
            jump start_model_download
        "Cancel":
            return


label start_model_download:
    $ DownloadModelChoice(dl_choice)
    return


label download_progress_label:
    $ _history = False
    $ download_progress = GetLocalAI().download_status_text()

    while GetLocalAI().is_downloading():
        $ download_progress = GetLocalAI().download_status_text()
        "[download_progress] {fast} {w=0.5}{nw}"

    $ RefreshAIStatus()

    if GetLocalAI().download_error:
        $ dl_error = GetLocalAI().download_error
        show screen error_popup(message="Download failed: [dl_error]")
        "Return to the game."
        return

    $ dl_new_model = GetLocalAI().last_downloaded_model
    if dl_new_model:
        $ persistent.local_model = dl_new_model
        $ renpy.save_persistent()
        $ AIRestartEngineAsync()
        "Download complete! [dl_new_model] is now selected. The AI engine is loading it."
    else:
        "Download finished."
    return

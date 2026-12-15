


label start:

    init python:
        import threading
        config.has_autosave = False
        config.has_quicksave = False
        config.autosave_on_quit = False
        config.autosave_on_choice = False

        def string_splitter(str, length):
            
            sentence_endings = re.compile(r'(?<=[.!?]) +')
            sentences = sentence_endings.split(str)
            
            wrapped_sentences = []
            current_part = ''
            
            for sentence in sentences:
                
                if len(current_part) + len(sentence) < length:
                    current_part += sentence + ' '
                else:
                    
                    if current_part:
                        wrapped_sentences.append(current_part.strip())
                    
                    current_part = sentence + ' '
            
            
            if current_part.strip():
                wrapped_sentences.append(current_part.strip())
            
            wrapped_sentences.reverse()
            return wrapped_sentences

        def speak(current_char_title, message):
            global cur_speaker
            """
            Specific formatting and customization for each character.
            Should be used in place of renpy.say()
            """
            if current_char_title == "Monika":
                cur_speaker = "m"
                monika(message)
            elif current_char_title == "Sayori":
                cur_speaker = "s"
                sayori(message)
            elif current_char_title == "Natsuki":
                cur_speaker = "n"
                natsuki(message)
            elif current_char_title == "Yuri":
                cur_speaker = "y"
                yuri(message)
            else:
                cur_speaker = "n_default"
                renpy.say("[current_char_title]", message)
            renpy.log(cur_speaker)

    $ input_popup_gui = True

    stop music fadeout 0.5

    if persistent.purgatory == True:
        jump space_zone
    else:
        call screen bio_screen


    return





label nameWorld_label:
    scene theme

    $ motto = renpy.random.randint(1,315)
    if motto == 15:
        scene black with dissolve
        play sound "<from 0 to 9>bgm/end-voice.ogg"
        $ renpy.pause(11, hard=True)
        jump ch0_motto

    "..."
    jump AICharacter

    return







define monika = Character("Monika", color="#ffffff", window_style="textbox_monika", who_outlines=[ (3, "#77a377") ])
define sayori = Character("Sayori", color="#ffffff", window_style="textbox_sayori", who_outlines=[ (3, "#7795a3") ])
define natsuki = Character("Natsuki", color="#ffffff", window_style="textbox_natsuki", who_outlines=[ (3, "#a3779f") ])
define yuri = Character("Yuri", color="#ffffff", window_style="textbox_yuri", who_outlines=[ (3, "#8f77a3") ])

default choice = None

label AICharacter:
    $ persistent.in_game = True
    $ renpy.save_persistent()
    stop music
    $ custom_quick_menu = True
    scene black with dissolve



    $ resume = None
    $ zone_type = None
    $ current_char = None
    $ current_char_title = None
    $ current_head = None
    $ current_left = None
    $ current_right = None
    $ current_background = None
    $ zone_type = None







    if character_name == "sayori" and persistent.first_sayori:
        $ Configs().create_from_hex(f"{config.basedir}/game/assets/audio/sfx/space.mp3", f"{config.basedir}/game/assets/audio/sfx/_space-lines.mp3")
        $ space_line = Info().getSpaceLines[3]["file"]
        $ space_line_time = Info().getSpaceLines[3]["time"]
        $ persistent.first_sayori = False
        $ renpy.save_persistent()

        $ renpy.sound.play(f"{space_line}", channel="sound", loop=None)

        scene s_kill_bg with Dissolve(space_line_time/2)
        $ renpy.pause(delay=space_line_time/2, hard=True)

        $ Configs().delete_egg(f"{config.basedir}/game/assets/audio/sfx/_space-lines.mp3")






    if num != None:
        if num >= 0:
            $ resume = True
            $ pathSetup = f"{config.basedir}/chats/"+persistent.chatFolderName[num]
            $ current_char = Data(path_to_user_dir=pathSetup).getSceneData("character")

            $ chatSetup = SetupChat(chat_name=persistent.chatFolderName[num], character_name=current_char)
            $ memory = Data(path_to_user_dir=pathSetup).getChathistory
            $ SetVariable("num", None)
            $ renpy.log(">>> in saved game")
    else:

        $ chatFolderName = renpy.input("Name This Realm: ", "realm", allow=" ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_").strip()
        $ chatSetup = SetupChat(chat_name=chatFolderName, character_name=character_name)
        $ pathSetup = chatSetup.setup(purgatory=False)


        $ chatSetup.is_generating = True
        $ threading.Thread(target=chatSetup.chat, args=(pathSetup, [], "hello")).start()

        $ _history = False
        $ wait_msg = ""


        while chatSetup.is_generating == True:

            $ wait_msg = wait_msg + "." if len(wait_msg) < 3 else "."
            "Loading[wait_msg] {fast} {w=0.7}{nw}"

        $ _history = True

        $ renpy.log(">>> starting new ")
        $ convo = chatSetup.generated_text




    if convo.startswith("<|Error|>"):
        $ convo = convo.replace("<|Error|>", "")
        show screen error_popup(message=convo)
        "Returning to main menu..."
        return





    $ memory = Data(path_to_user_dir=pathSetup).getChathistory
    $ current_char = Data(path_to_user_dir=pathSetup).getSceneData("character")
    $ current_char_title = current_char.title()
    $ current_head = Data(path_to_user_dir=pathSetup).getSceneData("head_sprite")
    $ current_left = Data(path_to_user_dir=pathSetup).getSceneData("left_sprite")
    $ current_right = Data(path_to_user_dir=pathSetup).getSceneData("right_sprite")
    $ current_background = Data(path_to_user_dir=pathSetup).getSceneData("background")
    $ zone_type = Data(path_to_user_dir=pathSetup).getSceneData("zone")




    if zone_type == "true":
        jump space_zone



    if current_background in ["bedroom.png", "club.png", "class.png", "closet.png", "corridor.png", "house.png", "kitchen.png", "sayori_bedroom.png", "residential.png"]:
        image _bg:
            im.Composite((1280, 720), (0, 0), f"bg/{current_background}")
        scene _bg
    else:
        image custom_bg:
            im.Composite((1280, 720), (0, 0), f"assets/imgs/bg/{current_background}")
        scene custom_bg



    if current_char in ["monika", "sayori", "natsuki", "yuri"]:
        image basic:
            im.Composite((960, 960), (0, 0), f"{current_char}/{current_left}", (0, 0), f"{current_char}/{current_right}", (0, 0), f"{current_char}/{current_head}")
            uppies
        image full_sprite:
            im.Composite((960, 960), (0, 0), f"{current_char}/{current_head}")
            uppies
    else:

        image custom_basic:
            im.Composite((960, 960), (0, 0), f"assets/imgs/characters/{current_char_title}/{current_left}", (0, 0), f"assets/imgs/characters/{current_char_title}/{current_right}", (0, 0), f"assets/imgs/characters/{current_char_title}/{current_head}")
            uppies
        image custom_full_sprite:
            im.Composite((960, 960), (0, 0), f"assets/imgs/characters/{current_char_title}/{current_head}")
            uppies





    if current_char in ["monika", "sayori", "natsuki", "yuri"]:
        if Info().full_sprites_check(current_char_title, current_head) != True:
            hide full_sprite
            show basic at t11
        else:
            hide basic
            show full_sprite at t11
    else:
        if Info().full_sprites_check(current_char_title, current_head) != True:
            hide custom_full_sprite
            show custom_basic at t11
        else:
            hide custom_basic
            show custom_full_sprite at t11



    if resume:
        $ last_msg = Data(path_to_user_dir=pathSetup).getLastMessageClean
        $ messages = string_splitter(last_msg, 255)

        while messages:
            $ message = messages.pop()
            if len(messages) > 0:
                $ message += '...'
            $ speak(current_char_title, message)
    else:
        $ speak(current_char_title, convo)


    show screen home_icon_screen




    $ main_event_loop = True
    while main_event_loop == True:
        $ user_msg = ""
        $ rnd_continue = renpy.random.randint(1, 6)
        $ current_char = Data(path_to_user_dir=pathSetup).getSceneData("character")

        if current_char != "" and rnd_continue == 4:

            $ user_msg = "continue"
        else:
            while user_msg.strip() == "":
                $ user_msg = renpy.input("Enter a message: ")

            if user_msg  == "init_end_sim" and character_name == "monika":
                $ main_event_loop = False

                $ persistent.purgatory_name = character_name
                $ renpy.save_persistent()
                $ persistent.purgatory = True
                $ renpy.save_persistent()

                jump purgatory_seq


            "You" "[user_msg] {fast} {nw}"



        $ chatSetup.is_generating = True
        $ threading.Thread(target=chatSetup.chat, args=(pathSetup, memory, user_msg)).start()

        $ _history = False
        $ wait_msg = ""


        while chatSetup.is_generating == True:
            $ wait_msg = wait_msg + "." if len(wait_msg) < 3 else "."
            "Loading[wait_msg] {fast} {w=0.7}{nw}"

        $ _history = True

        $ final_msg = chatSetup.generated_text
        $ raw_msg = Data(path_to_user_dir=pathSetup).getLastMessage

        $ current_char = Data(path_to_user_dir=pathSetup).getSceneData("character")
        $ current_char_title = current_char.title()
        $ current_head = Data(path_to_user_dir=pathSetup).getSceneData("head_sprite")
        $ current_left = Data(path_to_user_dir=pathSetup).getSceneData("left_sprite")
        $ current_right = Data(path_to_user_dir=pathSetup).getSceneData("right_sprite")
        $ current_background = Data(path_to_user_dir=pathSetup).getSceneData("background")


        if final_msg.startswith("<|Error|>"):
            $ final_msg = final_msg.replace("<|Error|>", "")
            show screen error_popup(message=final_msg)
        else:



            if current_background in ["bedroom.png", "club.png", "class.png", "closet.png", "corridor.png", "house.png", "kitchen.png", "sayori_bedroom.png", "residential.png"]:
                image _bg:
                    im.Composite((1280, 720), (0, 0), f"bg/{current_background}")
                scene _bg
            else:
                image custom_bg:
                    im.Composite((1280, 720), (0, 0), f"assets/imgs/bg/{current_background}")
                scene custom_bg



            if current_char in ["monika", "sayori", "natsuki", "yuri"]:
                image basic:
                    im.Composite((960, 960), (0, 0), f"{current_char}/{current_left}", (0, 0), f"{current_char}/{current_right}", (0, 0), f"{current_char}/{current_head}")
                    uppies
                image full_sprite:
                    im.Composite((960, 960), (0, 0), f"{current_char}/{current_head}")
                    uppies
            else:

                image custom_basic:
                    im.Composite((960, 960), (0, 0), f"assets/imgs/characters/{current_char_title}/{current_left}", (0, 0), f"assets/imgs/characters/{current_char_title}/{current_right}", (0, 0), f"assets/imgs/characters/{current_char_title}/{current_head}")
                    uppies
                image custom_full_sprite:
                    im.Composite((960, 960), (0, 0), f"assets/imgs/characters/{current_char_title}/{current_head}")
                    uppies



            if current_char in ["monika", "sayori", "natsuki", "yuri"]:
                if Info().full_sprites_check(current_char_title, current_head) != True:
                    hide full_sprite
                    show basic at t11
                else:
                    hide basic
                    show full_sprite at t11
            else:
                if Info().full_sprites_check(current_char_title, current_head) != True:
                    hide custom_full_sprite
                    show custom_basic at t11
                else:
                    hide custom_basic
                    show custom_full_sprite at t11

            $ messages = string_splitter(final_msg, 255)

            while messages:
                $ message = messages.pop()
                if len(messages) > 0:
                    $ message += '...'
                $ speak(current_char_title, message)

    return






label purgatory_seq:
    scene black with dissolve
    $ SetVariable("spacezone", True)
    "...Are you sure?"
    return


label endgame(pause_length=4.0):
    $ quick_menu = False
    stop music fadeout 2.0
    scene black
    show end
    with dissolve_scene_full
    pause pause_length
    $ quick_menu = True
    return
# Decompiled by unrpyc: https://github.com/CensoredUsername/unrpyc

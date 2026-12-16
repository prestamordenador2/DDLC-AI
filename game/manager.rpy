init python:
    import json
    import os
    import random
    import requests
    import math
    import time
    import base64
    import io
    import re


    with open(config.basedir + "/game/assets/prompts/prompt_templates.json", "r") as f:
        prompt = json.load(f)


    class AIManager():
        def __init__(self, character_name, chathistory, full_path, resume=False):
            self.character_name = character_name
            self.chathistory = chathistory
            self.full_path = full_path
            self.resume = resume
            self.NARRATION = False
            self.rnd = random.randint(1,7)
            self.retrying = False
            self.dbase = Data(path_to_user_dir=self.full_path)
        
        
        
        
        def get_char_name(self, aireply):
            
            
            if "[CHAR]" in aireply:
                pass    
            return self.character_name
        
        
        
        
        def controlMood(self, face, body):
            """Display different facial expressions"""
            spacezone = self.dbase.getSceneData("zone")
            if spacezone == "true":
                return self.dbase.updateSceneData("character", self.character_name)
            
            if not face or not body: return
            
            
            char_name = Configs().characters[self.character_name.title()]
            full_sprite_emotions = char_name["full_sprites"] 
            head_sprite = char_name["head"]
            leftside_sprite = char_name["left"]
            rightside_sprite = char_name["right"]
            
            self.dbase.updateSceneData("character", self.character_name)
            
            for h in head_sprite:
                if h == face.lower():
                    self.dbase.updateSceneData("head_sprite", head_sprite[h])
            
            if head_sprite in full_sprite_emotions:
                return
            
            
            for l in leftside_sprite:
                if l == body.lower():
                    self.dbase.updateSceneData("left_sprite", leftside_sprite[l])
            
            for rr in rightside_sprite:
                if rr == body.lower():
                    self.dbase.updateSceneData("right_sprite", rightside_sprite[rr])
        
        
        
        
        def controlBackground(self, scene):
            """Display different background image"""
            if not scene: return
            
            bg_scenes = Configs().bg_scenes
            for key in ('default', 'checks'):
                if scene in bg_scenes[key]:
                    return self.dbase.updateSceneData("background", bg_scenes[key][scene])
            
            return self.dbase.updateSceneData("background", bg_scenes['checks']["clubroom"])
        
        
        
        
        def safeResponse(self, raw_response):
            """A response that's not entirely raw. If the AI
            speaks out of character but still returns the correct
            format, only capture the format it outputs"""
            clean_response = raw_response
            spacezone = self.dbase.getSceneData("zone")
            if "[SCENE]" in clean_response:
                clean_response = "[SCENE]" + clean_response.split("[SCENE]")[1]
            
            elif spacezone == "true":
                clean_response =  "[CONTENT]" + clean_response.split("[CONTENT]")[1].strip()
            
            
            if "[CONTENT]" in clean_response:
                clean_response = re.sub(r'\*.*?\*', '', clean_response) 
            
            return clean_response
        
        
        
        
        def removeKeywords(self, reply):
            """Get rid of keywords and return a clean string"""
            
            def getContent(start, end, reply=reply):
                try:
                    content = reply.split(start)[1].split(end)[0].strip()
                    return content
                except IndexError:
                    return None
                except AttributeError:
                    return None
            
            char = getContent('[CHAR]', '[CONTENT]') 
            face = getContent('[FACE]', '[BODY]')
            body = getContent('[BODY]', '[CONTENT]')
            scene = getContent('[SCENE]', '[FACE]')
            
            reply = reply.split('[END]')[0] 
            if scene:
                
                
                
                reply = "[SCENE] " + reply.split("[SCENE]")[1]
            
            if "[CONTENT]" in reply:
                reply = reply.split("[CONTENT]")[1].strip()
                
                
                
                reply = re.sub(r'\*.*?\*', '', reply)
                
                reply = re.sub(r'\[.*?\]', '', reply)
            else:
                
                reply = "ERROR"
            
            return reply, char, face, body, scene
        
        
        
        def removePlaceholders(self):
            """remove placeholders in json files"""
            level_zone = ""
            
            try: level_normal = Info().getExamplePrompts[f"{self.character_name}"]
            except KeyError: level_normal = Info().getCustomPrompts[f"{self.character_name}"]
            
            
            if self.character_name in Info().whitelist_purgatory:
                level_zone = Info().getExamplePrompts[f"{self.character_name}_purgatory"]
            
            spacezone = self.dbase.getSceneData("zone")
            
            renpy.log(f">>> rmvPlace func: spacezone is {spacezone}")
            renpy.log(f">>> rmvPlace func (PERSISTENT): spacezone is {spacezone}")
            raw_examples = level_normal if spacezone != "true" else  level_zone
            
            
            bg_scenes = [s for s in Configs().bg_scenes["default"]]
            emotions = ', '.join([e for e in Configs().characters[self.character_name.title()]['head']]) if spacezone != "true" else ""
            backgrounds = ', '.join(bg_scenes)
            
            if spacezone != "true":
                string = raw_examples[0]['content'].replace("{{format}}", Info().format["roleplay"])
            else:
                string = raw_examples[0]['content'].replace("{{format}}", Info().format["purgatory"])
            
            string = string.replace("{{char}}", self.character_name)
            string = string.replace("{{emotes}}", emotions)
            string = string.replace("{{scenes}}", backgrounds)
            string = string.replace("{{user}}", persistent.playername)
            string = string.replace("{{body}}", Configs().body_types(self.character_name.title()))
            
            string = raw_examples[0]['content'] = string
            raw_examples[0]['content'] = string
            
            if spacezone != "true":
                with open(self.full_path + f"/full_history.json", 'w') as f:
                    json.dump(raw_examples + self.chathistory, f, indent=2)
            
            return raw_examples
        
        
        
        
        def checkForContextLimit(self, range=120, contains_system_prompt=False):
            """Estimates the amount of tokens in the chathistory.
            If the max context window for an LLM is set to (for eg.) 1024 then if the tokens
            exceed that amount, the start of the chathistory will be deleted.
            
            Both the user message and the assistant message.

            Args:
                range -- the amount of words it will take before clearing up the chat. eg.
                        if the max context window is 1024, with a range of 40 and the current
                        context of the chathistory is >= 984 then it will delete the chat (first 2 msgs or more)
                        once the current tokens reach 984 or higher.
                
                contains_system_prompt -- Determines if the first index should be deleted or skipped
                                        (which would typically be the system prompt)
            """
            
            max_tokens = int(persistent.context_window)
            delete_pos = 0 if contains_system_prompt == False else 1
            current_tokens = self.count_tokens()
            
            
            
            while (current_tokens) >= max_tokens - range:
                self.chathistory.pop(0 + delete_pos)
                self.chathistory.pop(1 + delete_pos)
                with open(f"{self.full_path}/chathistory.json", 'w') as f:
                    json.dump(self.chathistory, f, indent=2)
                print("***POPPED 2 MESSAGES***")
                current_tokens = self.count_tokens()
        
        
        
        
        def count_tokens(self):
            current_tokens = 0
            for content in self.chathistory:
                words_amnt = len(content['content'].split())
                current_tokens += words_amnt
            return current_tokens
        
        
        
        def checkForError(self, reply):
            """If An error happened with the API, return the Error"""
            try:
                if reply[0] == False:
                    false_return = reply[0]
                    error_message = reply[1]
                    return false_return, error_message
            except TypeError:
                return False


        def isOutOfCharacter(self, response):
            """True when the model answers as an AI instead of the character."""
            text = str(response or "").lower()
            patterns = (
                r"\bas an ai\b",
                r"\bai language model\b",
                r"\blanguage model\b",
                r"\bas a language model\b",
                r"\bas an? (?:ai|artificial intelligence|assistant)\b",
                r"\bi(?:'m| am|\u2019m) an? (?:ai|artificial intelligence|language model|assistant)\b",
                r"\bi(?:'m| am|\u2019m) (?:just |only )?an? (?:ai|language model)\b",
                r"\bi(?: do not| don't| don\u2019t) have (?:feelings|emotions)\b",
                r"\bnot a real person\b",
                r"\bi(?:'m| am|\u2019m) not a real person\b",
                r"\bi (?:cannot|can't|can\u2019t) (?:roleplay|role-play|continue (?:this|the) roleplay|engage in (?:this|the) roleplay)\b",
                r"\bthis is (?:just |only )?a (?:fictional )?(?:roleplay|role-play|simulation|game)\b",
                r"\bi(?:'m| am|\u2019m) sorry, but i (?:can't|cannot)\b",
            )
            for pattern in patterns:
                if re.search(pattern, text):
                    return True
            return False
        
        
        
        
        def checkForPurgatory(self):
            """This puts the prompt template into the
            chathistory file instead of having it be empty."""
            spacezone = self.dbase.getSceneData("zone")
            if spacezone == "true":
                with open(f"{self.full_path}/chathistory.json", 'w') as f:
                    json.dump(self.chathistory, f, indent=2)
        
        
        def checkForBadFormat(self, response):
            """Normalise tag order and replace values that the sprites do not have."""
            spacezone = self.dbase.getSceneData("zone")
            response = ' '.join(str(response).split())

            if spacezone == "true":
                if "[CONTENT]" not in response:
                    text = re.sub(r'\[.*?\]', '', response).strip()
                    text = text or "Hmm..."
                    return "[CONTENT] " + text + " [END]"
                text = response.split("[CONTENT]", 1)[1].split("[END]", 1)[0].strip()
                text = re.sub(r'\[.*?\]', '', text).strip() or "Hmm..."
                return "[CONTENT] " + text + " [END]"

            if not all(tag in response for tag in ("[SCENE]", "[FACE]", "[BODY]", "[CONTENT]")):
                # If only the labels are missing, keep the spoken text and use safe defaults.
                if "[CONTENT]" in response:
                    text = response.split("[CONTENT]", 1)[1].split("[END]", 1)[0]
                    text = re.sub(r'\[.*?\]', '', text).strip()
                else:
                    text = re.sub(r'\[.*?\]', '', response).strip()
                if not text:
                    return Info().getReminder["generic_response"]
                char_data = Configs().characters[self.character_name.title()]
                fallback_face = "happy" if "happy" in char_data["head"] else list(char_data["head"].keys())[0]
                return "[SCENE] clubroom [FACE] %s [BODY] relaxed [CONTENT] %s [END]" % (fallback_face, text)

            def getTag(tag, next_tag):
                try:
                    value = response.split(tag, 1)[1].split(next_tag, 1)[0]
                except IndexError:
                    return ""
                return value.strip().strip(":").strip().strip("\"'").strip().lower()

            scene = getTag("[SCENE]", "[FACE]")
            face = getTag("[FACE]", "[BODY]")
            body = getTag("[BODY]", "[CONTENT]")
            content = response.split("[CONTENT]", 1)[1].split("[END]", 1)[0].strip()
            content = re.sub(r'\[.*?\]', '', content).strip()
            if not content:
                content = "..."

            char_data = Configs().characters[self.character_name.title()]
            allowed_faces = list(char_data["head"].keys())
            if face not in allowed_faces:
                face = "happy" if "happy" in allowed_faces else random.choice(allowed_faces)

            allowed_bodies = list(char_data["left"].keys()) + list(char_data["right"].keys())
            if body not in allowed_bodies:
                body = "relaxed" if "relaxed" in allowed_bodies else allowed_bodies[0]

            bg_scenes = Configs().bg_scenes
            if scene not in bg_scenes["default"] and scene not in bg_scenes["checks"]:
                scene = "clubroom"

            return "[SCENE] %s [FACE] %s [BODY] %s [CONTENT] %s [END]" % (scene, face, body, content)
        
        
        
        def modelChoices(self, prompt):
            return TextModel().getLLM(prompt=prompt)
        
        
        def ai_response(self, userInput):
            """Gets ai generated text based off given prompt"""
            
            reminder = ""
            spacezone = self.dbase.getSceneData("zone")
            
            renpy.log(f">>> ai response func: spacezone is {spacezone}")
            if spacezone != "true":
                emotions = ', '.join([e for e in Configs().characters[self.character_name.title()]['head']])
                parts =  Configs().body_types(self.character_name.title())
                reminder = "" if self.retrying == False else Info().getReminder["emotes"].replace("{{emotes}}", emotions).replace("{{body}}", parts).replace("{{char}}", self.character_name)
            
            self.checkForPurgatory()
            
            
            user_message = userInput + reminder
            self.chathistory.append({"role": "user", "content": user_message})
            
            
            self.checkForContextLimit()
            examples = self.removePlaceholders()
            
            guard = Info().getReminder.get("roleplay_guard", "").replace("{{char}}", self.character_name)
            response = ""
            for attempt in range(3):
                history = self.chathistory
                if attempt > 0 and guard:
                    history = self.chathistory[:-1] + [{
                        "role": "user",
                        "content": self.chathistory[-1]["content"] + guard,
                    }]
                contextAndUserMsg = examples + history if spacezone != "true" else history
                response = self.modelChoices(contextAndUserMsg)
                
                check_error = self.checkForError(response)
                if check_error:
                    return check_error[1]
                
                if not self.isOutOfCharacter(response):
                    break
                renpy.log("AI reply was out of character; retrying in character (attempt %d)." % (attempt + 1))
            
            response = ' '.join(response.split())
            if self.isOutOfCharacter(response):
                if spacezone == "true":
                    response = "[CONTENT] ... [END]"
                else:
                    response = Info().getReminder["generic_response"]
            response = self.checkForBadFormat(response)
            
            
            reply, _, face, body, scene = self.removeKeywords(response)
            
            
            
            response = self.safeResponse(response)
            response = response.split('[END]')[0] + " [END]"
            
            
            if response.startswith("[FACE]") and "[BODY]" not in response:
                response = Info().getReminder["generic_response"]
            
            self.chathistory.append({"role": "assistant", "content": response})
            
            self.controlMood(face, body)
            self.controlBackground(scene)
            
            with open(f"{self.full_path}/chathistory.json", 'w') as f:
                json.dump(self.chathistory, f, indent=2)
            return reply
# Decompiled by unrpyc: https://github.com/CensoredUsername/unrpyc

"""Offline fixtures for --dry-run (tests the whole production pipeline without any API / key)."""
UND = {"chapter_title": "Ikigai: The Art of Staying Young While Growing Old (dry-run fixture)",
       "core_message": "A reason to get up each morning keeps people vital; purposeful activity beats idle retirement.",
       "key_ideas": ["ikigai = reason for being", "Ogimi elders stay active"], "conclusion": "Purpose over rest.",
       "safe_facts": ["Ikigai is a Japanese concept of a reason for being"], "do_not_claim": [], "confidence": "high"}
STORY = {"title": "Kishan Kaka ka Chaak", "lesson_link": "purpose keeps him alive", "setting": "Rajasthan village",
         "characters": [
             {"id": "kishan", "name": "Kishan Kaka", "role": "old potter",
              "visual_bible": "75-year-old Rajasthani potter, deep-lined face, white moustache, saffron turban, "
                              "off-white angarkha, red shawl, one wooden clay tool in his hand"},
             {"id": "son", "name": "Kishan Kaka's son", "role": "worried son",
              "visual_bible": "35-year-old Rajasthani man, short dark hair, warm brown skin, blue turban, "
                              "indigo kurta, cream dhoti, kind concerned eyes"}
         ],
         "beats": ["dawn at wheel", "son insists retire", "city decline", "return", "ikigai"]}
_S = [("रिटायरमेंट आराम देता है… या चुपके से हमें बूढ़ा कर देता है?", "Dawn over a Rajput village, an old potter silhouetted at his wheel", "push_in"),
      ("गाँव के कुम्हार किशन काका पचहत्तर के थे, फिर भी रोज़ सूरज से पहले चाक पर बैठ जाते।", "Kishan Kaka shaping a clay pot at dusk-pink sky, kiln smoke", "pan_right"),
      ("बेटे ने कहा, बाबा, अब आराम कीजिए, शहर चलिए।", "Kishan Kaka's son in an indigo kurta and blue turban pleading with the old potter in a courtyard", "static_drift"),
      ("शहर में सब था, बस सुबह उठने की कोई वजह नहीं थी। काका खिड़की से आसमान ताकते, और मुरझाते गए।", "Kishan Kaka gazing alone from a haveli window, muted colours", "pull_out"),
      ("बेटा उन्हें वापस गाँव ले आया। मिट्टी छूते ही चाक घूम उठा, और काका की आँखों में चमक लौट आई।", "The son standing beside Kishan Kaka as he touches wet clay, the wheel spinning, golden light", "tilt_up"),
      ("ओकिनावा के लोग इसे इकिगाई कहते हैं, सुबह उठने की वजह।", "Village of lotus ponds and sunrise, peacocks", "pan_left"),
      ("इकिगाई किताब कहती है, लंबी ज़िंदगी का राज़ आराम नहीं, मक़सद है। आपकी सुबह की वजह क्या है?", "Kishan Kaka and his son smiling together at sunrise, holding a finished pot", "push_in")]
PLAN = {"title_hi": "सुबह की वजह", "music_mood": "hopeful", "caption_hi": "आपकी सुबह की वजह क्या है? #ikigai #books #hindi #reels #purpose",
        "scenes": [{"id": i + 1, "narration_hi": n, "visual_en": v,
                    "characters": ["kishan"] if i in (1, 3) else
                                  ["kishan", "son"] if i in (2, 4, 6) else [],
                    "camera": c, "animation_prompt": "gentle sway of cloth, drifting smoke", "mood": "warm"}
                   for i, (n, v, c) in enumerate(_S)]}


class MockLLM:
    def json(self, stage, *a, **k):
        return {"understand": UND, "story": STORY, "plan": PLAN, "review": {"ok": True, "issues": []},
                "critic": {"style": 9, "consistency": 9, "match": 9, "artifacts": False, "issues": ""},
                "retime": {"narrations": [s[0] for s in _S]}}[stage]

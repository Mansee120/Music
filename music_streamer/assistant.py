"""Built-in multilingual assistant for the Music Streamer project.

The assistant answers questions about the project (using it, scenarios,
moods, scores, refinement, exports, the database, ...) and replies in the
language the user writes in. English, Marathi and Hindi are supported
fully; other languages are detected and answered in English with a note.

It is deterministic and dependency-free - no model download, no network.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

SUPPORTED = {
    "en": "English",
    "mr": "Marathi",
    "hi": "Hindi",
}

# Scripts we can recognize but do not (yet) reply in.
_OTHER_SCRIPTS = [
    ("Tamil", r"[\u0B80-\u0BFF]"),
    ("Telugu", r"[\u0C00-\u0C7F]"),
    ("Kannada", r"[\u0C80-\u0CFF]"),
    ("Bengali", r"[\u0980-\u09FF]"),
    ("Gujarati", r"[\u0A80-\u0AFF]"),
    ("Gurmukhi", r"[\u0A00-\u0A7F]"),
    ("Arabic", r"[\u0600-\u06FF]"),
    ("Cyrillic", r"[\u0400-\u04FF]"),
    ("Greek", r"[\u0370-\u03FF]"),
    ("Japanese", r"[\u3040-\u30FF]"),
    ("Chinese", r"[\u4E00-\u9FFF]"),
    ("Korean", r"[\uAC00-\uD7AF]"),
    ("Thai", r"[\u0E00-\u0E7F]"),
]

_MARATHI_MARKERS = ("मराठी", "काय", "कसे", "कसा", "कशी", "आहे", "मला", "हवी", "हवे", "करा",
                    "नाही", "चालव", "पाहिजे", "द्या")
_HINDI_MARKERS = ("हिंदी", "क्या", "कैसे", "कैसा", "है", "मुझे", "चाहिए", "करो", "करें",
                  "नहीं", "चलाओ", "बताओ", "दीजिए")


def detect_language(text: str) -> str:
    """Return 'en', 'mr', 'hi', or the name of an unsupported script."""
    text = text or ""
    for script, pattern in _OTHER_SCRIPTS:
        if re.search(pattern, text):
            return script
    if re.search(r"[\u0900-\u097F]", text):
        marathi = sum(1 for marker in _MARATHI_MARKERS if marker in text)
        hindi = sum(1 for marker in _HINDI_MARKERS if marker in text)
        if hindi > marathi:
            return "hi"
        return "mr"
    return "en"


INTENTS: List[Dict[str, Any]] = [
    {
        "name": "greeting",
        "keywords": {
            "en": ["hello", "hi ", "hey", "namaste", "good morning", "good evening"],
            "mr": ["नमस्कार", "हॅलो", "हाय"],
            "hi": ["नमस्ते", "हैलो", "हाय"],
        },
        "replies": {
            "en": "Hello! I can help you use Music Streamer - running the studio, writing scenarios, understanding scores, or exporting results. What would you like to know?",
            "mr": "नमस्कार! मी Music Streamer वापरण्यास मदत करू शकतो - स्टुडिओ चालवणे, सिनारिओ लिहिणे, स्कोअर समजून घेणे किंवा निकाल एक्सपोर्ट करणे. तुम्हाला काय जाणून घ्यायचे आहे?",
            "hi": "नमस्ते! मैं Music Streamer इस्तेमाल में मदद कर सकता हूँ - स्टूडियो चलाना, परिदृश्य लिखना, स्कोर समझना या परिणाम एक्सपोर्ट करना. आप क्या जानना चाहेंगे?",
        },
    },
    {
        "name": "thanks",
        "keywords": {
            "en": ["thanks", "thank you", "appreciate"],
            "mr": ["धन्यवाद", "आभार"],
            "hi": ["धन्यवाद", "शुक्रिया"],
        },
        "replies": {
            "en": "Happy to help. Ask me anything else about the project.",
            "mr": "मदत करून आनंद झाला. प्रकल्पाबद्दल अजून काही विचारा.",
            "hi": "मदद करके खुशी हुई. प्रोजेक्ट के बारे में और कुछ पूछिए.",
        },
    },
    {
        "name": "about",
        "keywords": {
            "en": ["about", "what is this", "what is the project", "explain the project", "survey", "paper"],
            "mr": ["प्रकल्प", "बद्दल", "काय आहे", "स्पष्ट", "पेपर"],
            "hi": ["प्रोजेक्ट", "बारे", "क्या है", "समझाओ", "पेपर"],
        },
        "replies": {
            "en": "Music Streamer turns a video plus a scenario prompt into a soundtrack. It samples frames, captions them, builds an event timeline, plans music segment by segment, synthesizes audio, and repairs the result in a bounded feedback loop. The theory comes from the survey paper in docs/.",
            "mr": "Music Streamer व्हिडिओ आणि सिनारिओमधून संगीत तयार करते. ते फ्रेम्स सॅम्पल करते, कॅप्शन देते, इव्हेंट टाइमलाइन बनवते, संगीत सेगमेंटनुसार प्लॅन करते, ऑडिओ सिंथेसाइझ करते आणि मर्यादित फीडबॅक लूपमध्ये सुधारणा करते. सिद्धांत docs/ मधील सर्व्हे पेपरमध्ये आहे.",
            "hi": "Music Streamer वीडियो और परिदृश्य से साउंडट्रैक बनाता है. यह फ्रेम सैंपल करता है, कैप्शन देता है, इवेंट टाइमलाइन बनाता है, संगीत की योजना बनाता है, ऑडियो सिंथेसाइज़ करता है और सीमित फीडबैक लूप में सुधार करता है. सिद्धांत docs/ की सर्वे पेपर में है.",
        },
    },
    {
        "name": "howto",
        "keywords": {
            "en": ["how to", "how do i", "run", "start", "use", "usage", "install", "launch", "command", "setup"],
            "mr": ["कसे", "कसा", "कशी", "चालवा", "वापर", "सुरू", "इंस्टॉल", "कमांड"],
            "hi": ["कैसे", "चलाएं", "चलाना", "इस्तेमाल", "शुरू", "इंस्टॉल", "कमांड"],
        },
        "replies": {
            "en": "Two ways: run `python main.py --demo` in the terminal, or run `python web/app.py` and open http://127.0.0.1:8000. In the browser Studio, keep the demo clip ticked, write a scenario and press Generate soundtrack.",
            "mr": "दोन मार्ग: टर्मिनलमध्ये `python main.py --demo` चालवा, किंवा `python web/app.py` चालवून http://127.0.0.1:8000 उघडा. ब्राउझरच्या स्टुडिओमध्ये डेमो क्लिप ठेवून सिनारिओ लिहा आणि 'Generate soundtrack' दाबा.",
            "hi": "दो तरीके: टर्मिनल में `python main.py --demo`, या `python web/app.py` चलाकर http://127.0.0.1:8000 खोलें. ब्राउज़र स्टूडियो में डेमो क्लिप रखें, परिदृश्य लिखें और 'Generate soundtrack' दबाएं.",
        },
    },
    {
        "name": "scenario",
        "keywords": {
            "en": ["scenario", "prompt", "example", "describe", "write a prompt"],
            "mr": ["सिनारिओ", "प्रॉम्प्ट", "उदाहरण", "लिहा"],
            "hi": ["परिदृश्य", "सिनेरियो", "प्रॉम्प्ट", "उदाहरण", "लिखें"],
        },
        "replies": {
            "en": "Describe the feeling, style and instruments you want, e.g. 'epic fantasy soundtrack that builds during action' or 'melancholic piano score for a rainy evening'. The preset chips in the Studio fill in ready examples.",
            "mr": "तुम्हाला हवे असलेले भाव, शैली आणि वाद्ये वर्णन करा, उदा. 'epic fantasy soundtrack that builds during action' किंवा 'melancholic piano score for a rainy evening'. स्टुडिओमधील चिप्स उदाहरणे भरतात.",
            "hi": "अपनी पसंद का भाव, शैली और वाद्य लिखें, जैसे 'epic fantasy soundtrack that builds during action' या 'melancholic piano score for a rainy evening'. स्टूडियो के चिप्स उदाहरण भर देते हैं.",
        },
    },
    {
        "name": "moods",
        "keywords": {
            "en": ["mood", "style", "genre", "instrument", "what music"],
            "mr": ["मूड", "शैली", "प्रकार", "वाद्य", "संगीत"],
            "hi": ["मूड", "शैली", "प्रकार", "वाद्य", "संगीत"],
        },
        "replies": {
            "en": "The planner understands 17 moods - peaceful, calm, happy, warm, emotional, sad, suspense, tense, dark, action, energetic, epic, triumphant, celebration, dreamy, mysterious and fantasy - each with its own scale, tempo and instrument palette.",
            "mr": "प्लॅनर 17 मूड्स समजते - peaceful, calm, happy, warm, emotional, sad, suspense, tense, dark, action, energetic, epic, triumphant, celebration, dreamy, mysterious आणि fantasy - प्रत्येकाची स्वतःची स्केल, टेम्पो आणि वाद्ये आहेत.",
            "hi": "प्लानर 17 मूड समझता है - peaceful, calm, happy, warm, emotional, sad, suspense, tense, dark, action, energetic, epic, triumphant, celebration, dreamy, mysterious और fantasy - हर एक का अपना स्केल, टेम्पो और वाद्य है.",
        },
    },
    {
        "name": "scores",
        "keywords": {
            "en": ["score", "metric", "semantic", "emotion", "temporal", "fitness", "clap", "evaluate", "meaning"],
            "mr": ["स्कोअर", "गुण", "मेट्रिक", "अर्थ", "मूल्यांकन"],
            "hi": ["स्कोर", "मेट्रिक", "अर्थ", "मूल्यांकन"],
        },
        "replies": {
            "en": "S_semantic measures how well the audio matches the intended style, S_emotion checks valence-arousal agreement with the video's affect, S_temporal counts matched scene transitions, and S_total combines them (weights 0.35 / 0.25 / 0.30) minus an artifact penalty. All are 0-1, higher is better.",
            "mr": "S_semantic ऑडिओ व इच्छित शैलीची जुळणी मोजते, S_emotion भावनात्मक जुळणी तपासते, S_temporal दृश्य बदलांची जुळणी मोजते आणि S_total सर्व एकत्र करते (वजने 0.35 / 0.25 / 0.30) विकृतीचा दंड वजा करून. सर्व 0-1, जास्त चांगले.",
            "hi": "S_semantic ऑडियो और इच्छित शैली का मेल मापता है, S_emotion भावनात्मक मेल जाँचता है, S_temporal दृश्य बदलों का मेल गिनता है, और S_total सब मिलाकर (भार 0.35 / 0.25 / 0.30) विकृति की सज़ा घटाता है. सब 0-1, ज़्यादा बेहतर.",
        },
    },
    {
        "name": "refinement",
        "keywords": {
            "en": ["refine", "repair", "loop", "improve", "iteration", "feedback"],
            "mr": ["सुधारणा", "पुनरावृत्ती", "रिफाइन", "फीडबॅक"],
            "hi": ["सुधार", "दोहराव", "रिफाइन", "फीडबैक"],
        },
        "replies": {
            "en": "If S_total is below 0.72, the weakest component is repaired with targeted tags (instrumentation, tempo/energy, boundary snapping), the clip is regenerated, and the best candidate is kept - at most two extra attempts, so cloud cost stays bounded.",
            "mr": "S_total 0.72 पेक्षा कमी असल्यास सर्वात कमकुवत घटक लक्ष्यित बदलांनी सुधारला जातो (वाद्ये, टेम्पो/ऊर्जा, सीमा जुळवणे), क्लिप पुन्हा तयार होते आणि सर्वोत्तम उमेदवार ठेवला जातो - जास्तीत जास्त दोन अतिरिक्त प्रयत्न.",
            "hi": "अगर S_total 0.72 से कम है तो सबसे कमज़ोर हिस्सा लक्षित बदलावों से सुधारा जाता है (वाद्य, टेम्पो/ऊर्जा, सीमा मिलान), क्लिप फिर बनती है और सबसे अच्छा उम्मीदवार रखा जाता है - अधिकतम दो अतिरिक्त प्रयास.",
        },
    },
    {
        "name": "exports",
        "keywords": {
            "en": ["export", "download", "midi", "srt", "pdf", "csv", "caption", "subtitle"],
            "mr": ["एक्सपोर्ट", "डाउनलोड", "मिडी", "पीडीएफ", "सीएसव्ही", "सबटायटल"],
            "hi": ["एक्सपोर्ट", "डाउनलोड", "मिडी", "पीडीएफ", "सीएसवी", "सबटाइटल"],
        },
        "replies": {
            "en": "Each run can be downloaded as WAV, plan JSON, MIDI, SRT captions and a PDF report; the History view also exports every run as CSV.",
            "mr": "प्रत्येक रन WAV, प्लॅन JSON, MIDI, SRT सबटायटल्स आणि PDF रिपोर्ट म्हणून डाउनलोड करता येते; हिस्टरी व्ह्यू सर्व रन्स CSV मध्येही एक्सपोर्ट करते.",
            "hi": "हर रन WAV, प्लान JSON, MIDI, SRT सबटाइटल और PDF रिपोर्ट के रूप में डाउनलोड हो सकता है; हिस्ट्री व्यू सभी रन CSV में भी एक्सपोर्ट करता है.",
        },
    },
    {
        "name": "listening",
        "keywords": {
            "en": ["listening", "a/b", "ab test", "rate", "human evaluation", "likert"],
            "mr": ["ऐकण्याची चाचणी", "तुलना", "रेटिंग", "मानवी मूल्यांकन"],
            "hi": ["सुनने का परीक्षण", "तुलना", "रेटिंग", "मानवी मूल्यांकन"],
        },
        "replies": {
            "en": "The Listening test view plays two stored runs side by side and stores your A / Tie / B votes for naturalness, emotional appropriateness and synchronization in the database.",
            "mr": "ऐकण्याची चाचणी व्ह्यू दोन जतन केलेल्या रन्स शेजारी शेजारी वाजवते आणि नैसर्गिकता, भावनात्मक योग्यता व सिंक्रोनायझेशनसाठी तुमची A / Tie / B मते डेटाबेसमध्ये जतन करते.",
            "hi": "सुनने का परीक्षण व्यू दो सेव किए रन साथ-साथ बजाता है और स्वाभाविकता, भावनात्मक उपयुक्तता व सिंक के लिए आपके A / Tie / B वोट डेटाबेस में सेव करता है.",
        },
    },
    {
        "name": "batch",
        "keywords": {
            "en": ["batch", "queue", "multiple scenarios", "many at once"],
            "mr": ["बॅच", "रांग", "अनेक सिनारिओ"],
            "hi": ["बैच", "कतार", "कई परिदृश्य"],
        },
        "replies": {
            "en": "Batch processing runs several scenario prompts on the same clip one after another. Type one scenario per line and queue them; progress appears in a table and each run is saved to history.",
            "mr": "बॅच प्रोसेसिंग एकाच क्लिपवर अनेक सिनारिओ एकामागून एक चालवते. प्रत्येक ओळीत एक सिनारिओ टाका आणि रांगेत लावा; प्रगती टेबलमध्ये दिसते आणि प्रत्येक रन इतिहासात जतन होते.",
            "hi": "बैच प्रोसेसिंग एक ही क्लिप पर कई परिदृश्य एक के बाद एक चलाती है. हर पंक्ति में एक परिदृश्य लिखें और कतार में लगाएं; प्रगति तालिका में दिखती है और हर रन इतिहास में सेव होता है.",
        },
    },
    {
        "name": "history",
        "keywords": {
            "en": ["history", "database", "sqlite", "saved", "stored", "favorite", "compare runs"],
            "mr": ["इतिहास", "डेटाबेस", "जतन", "आवडते", "तुलना"],
            "hi": ["इतिहास", "डेटाबेस", "सेव", "पसंदीदा", "तुलना"],
        },
        "replies": {
            "en": "Every run is stored in the SQLite database (data/runs.db) with its plan, scores and artifacts. The History view lets you search, sort, favorite, compare, reopen or delete runs.",
            "mr": "प्रत्येक रन SQLite डेटाबेसमध्ये (data/runs.db) प्लॅन, स्कोअर आणि फाइल्ससह जतन होते. हिस्टरी व्ह्यूमध्ये तुम्ही शोधू, क्रमवारी लावू, आवडते चिन्हांकित करू, तुलना करू, पुन्हा उघडू किंवा हटवू शकता.",
            "hi": "हर रन SQLite डेटाबेस (data/runs.db) में प्लान, स्कोर और फ़ाइलों के साथ सेव होता है. हिस्ट्री व्यू में आप खोज, क्रम, पसंदीदा चिह्न, तुलना, फिर से खोलना या हटाना कर सकते हैं.",
        },
    },
    {
        "name": "languages",
        "keywords": {
            "en": ["language", "languages", "marathi", "hindi", "speak", "translate", "which language"],
            "mr": ["भाषा", "मराठी", "हिंदी", "बोलता"],
            "hi": ["भाषा", "मराठी", "हिंदी", "बोलते"],
        },
        "replies": {
            "en": "I can reply in English, Marathi and Hindi right now, and I always try the language you write in first. Other languages are detected, and I answer those in English for now.",
            "mr": "मी सध्या इंग्रजी, मराठी आणि हिंदीमध्ये उत्तर देऊ शकतो आणि तुम्ही ज्या भाषेत लिहिता त्यातच उत्तर देण्याचा प्रयत्न करतो. इतर भाषा ओळखल्या जातात, पण सध्या त्यांना इंग्रजीत उत्तर देतो.",
            "hi": "मैं अभी अंग्रेज़ी, मराठी और हिंदी में जवाब दे सकता हूँ और जिस भाषा में आप लिखते हैं उसी में जवाब देने की कोशिश करता हूँ. बाकी भाषाएँ पहचानी जाती हैं, पर अभी उन्हें अंग्रेज़ी में जवाब देता हूँ.",
        },
    },
    {
        "name": "help",
        "keywords": {
            "en": ["help", "support", "guide", "what can you do", "menu"],
            "mr": ["मदत", "मार्गदर्शन", "काय करू शकता"],
            "hi": ["मदद", "गाइड", "क्या कर सकते हो"],
        },
        "replies": {
            "en": "Ask me about running the project, writing scenarios, moods, scores, refinement, exports, listening tests, batches or the database. I speak English, Marathi and Hindi.",
            "mr": "मला प्रकल्प चालवणे, सिनारिओ लिहिणे, मूड्स, स्कोअर, सुधारणा, एक्सपोर्ट, चाचण्या, बॅच किंवा डेटाबेस याबद्दल विचारा. मी इंग्रजी, मराठी आणि हिंदी बोलतो.",
            "hi": "मुझसे प्रोजेक्ट चलाना, परिदृश्य लिखना, मूड, स्कोर, सुधार, एक्सपोर्ट, परीक्षण, बैच या डेटाबेस के बारे में पूछिए. मैं अंग्रेज़ी, मराठी और हिंदी बोलता हूँ.",
        },
    },
]

_FALLBACK = {
    "en": "I did not catch that. Try asking about running the project, scenario prompts, scores, exports or the listening test - in English, Marathi or Hindi.",
    "mr": "मला ते समजले नाही. प्रकल्प चालवणे, सिनारिओ, स्कोअर, एक्सपोर्ट किंवा चाचणीबद्दल विचारून पहा - इंग्रजी, मराठी किंवा हिंदीमध्ये.",
    "hi": "मैं समझ नहीं पाया. प्रोजेक्ट चलाना, परिदृश्य, स्कोर, एक्सपोर्ट या परीक्षण के बारे में पूछिए - अंग्रेज़ी, मराठी या हिंदी में.",
}


def _normalize(text: str) -> str:
    return " " + re.sub(r"\s+", " ", (text or "").lower()).strip() + " "


def _match_intent(normalized: str, language: str):
    best = None
    best_score = 0
    for intent in INTENTS:
        score = 0
        for lang, weight in ((language, 2), ("en", 1)):
            for keyword in intent["keywords"].get(lang, []):
                if keyword in normalized:
                    score += weight
        if score > best_score:
            best, best_score = intent, score
    return best


def answer(message: str) -> Dict[str, Any]:
    """Answer a message in the user's language and return structured metadata."""
    language = detect_language(message)
    supported = language in SUPPORTED
    reply_language = language if supported else "en"

    normalized = _normalize(message)
    intent = _match_intent(normalized, reply_language)
    if intent is None:
        reply = _FALLBACK[reply_language]
        name = "fallback"
    else:
        reply = intent["replies"].get(reply_language) or intent["replies"]["en"]
        name = intent["name"]

    if not supported:
        reply = ("I detected %s script. I can answer in English, Hindi or Marathi for now. "
                 % language) + reply

    return {
        "reply": reply,
        "language": reply_language,
        "language_name": SUPPORTED[reply_language],
        "detected": language,
        "intent": name,
    }

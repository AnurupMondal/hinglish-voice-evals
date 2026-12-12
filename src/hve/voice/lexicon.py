"""Roman Hinglish words and their Devanagari spelling, for the text-to-speech front end.

Hindi voices read Devanagari well and Roman Hindi badly ("kal" comes out as "cal"). Sarvam's
own examples write the Hindi words in Devanagari and keep English words in Latin script, so the
front end does the same. The list covers the words a clinic receptionist and her callers use;
anything not in it stays in Latin script, which the voice reads as English. `coverage()` in
frontend.py measures how much of a run's text the list actually covers."""

from __future__ import annotations

HINDI: dict[str, str] = {
    # pronouns, particles, common verbs
    "main": "मैं", "mai": "मैं", "mein": "में", "me": "में", "hum": "हम", "aap": "आप", "aapka": "आपका",
    "aapki": "आपकी", "aapke": "आपके", "aapko": "आपको", "aapne": "आपने", "tum": "तुम", "mera": "मेरा",
    "meri": "मेरी", "mere": "मेरे", "mujhe": "मुझे", "humein": "हमें", "hamara": "हमारा", "unka": "उनका",
    "unki": "उनकी", "unke": "उनके", "woh": "वो", "wo": "वो", "yeh": "ये", "ye": "ये", "is": "इस", "us": "उस",
    "ka": "का", "ki": "की", "ke": "के", "ko": "को", "se": "से", "par": "पर", "pe": "पे", "tak": "तक",
    "aur": "और", "ya": "या", "bhi": "भी", "hi": "ही", "toh": "तो", "to": "तो", "na": "ना", "nahi": "नहीं",
    "nahin": "नहीं", "mat": "मत", "haan": "हाँ", "ha": "हाँ", "ji": "जी", "jee": "जी", "kya": "क्या", "kab": "कब",
    "kaun": "कौन", "kaunsa": "कौनसा", "kaunsi": "कौनसी", "kaise": "कैसे", "kitne": "कितने", "kitna": "कितना",
    "kahan": "कहाँ", "kyun": "क्यों", "kyunki": "क्योंकि", "agar": "अगर", "lekin": "लेकिन",
    "hai": "है", "hain": "हैं", "ho": "हो", "hoon": "हूँ", "hun": "हूँ", "tha": "था", "thi": "थी", "the": "थे",
    "hoga": "होगा", "hogi": "होगी", "hoge": "होंगे", "raha": "रहा", "rahi": "रही", "rahe": "रहे",
    "kar": "कर", "karna": "करना", "karni": "करनी", "karte": "करते", "karti": "करती", "karta": "करता",
    "karke": "करके", "kariye": "करिए", "kijiye": "कीजिए", "karoon": "करूँ", "karun": "करूँ", "karein": "करें",
    "kiya": "किया", "diya": "दिया", "di": "दी", "de": "दे", "dijiye": "दीजिए", "dena": "देना",
    "le": "ले", "lijiye": "लीजिए", "lena": "लेना", "liya": "लिया", "gaya": "गया", "gayi": "गई", "gaye": "गए",
    "jayega": "जाएगा", "jayegi": "जाएगी", "jaayega": "जाएगा", "jaata": "जाता", "jaati": "जाती", "ja": "जा",
    "sakti": "सकती", "sakta": "सकता", "sakte": "सकते", "chahiye": "चाहिए", "chahte": "चाहते", "chahti": "चाहती",
    "chahta": "चाहता", "bataiye": "बताइए", "batayein": "बताएँ", "batana": "बताना", "bata": "बता", "bolo": "बोलो",
    "boliye": "बोलिए", "baat": "बात", "madad": "मदद", "dekhti": "देखती", "dekhta": "देखता", "dekh": "देख",
    "dekhiye": "देखिए", "milega": "मिलेगा", "milegi": "मिलेगी", "mil": "मिल", "rakh": "रख", "rakhna": "रखना",
    "aana": "आना", "aaiye": "आइए", "aa": "आ", "aaye": "आए", "aayenge": "आएँगे", "aaungi": "आऊँगी",
    "aaunga": "आऊँगा", "hua": "हुआ", "hui": "हुई", "hue": "हुए", "rahega": "रहेगा", "rahegi": "रहेगी",
    "chalega": "चलेगा", "chalegi": "चलेगी", "sun": "सुन", "suniye": "सुनिए", "samajh": "समझ", "likh": "लिख",
    "likhiye": "लिखिए", "pata": "पता", "lag": "लग", "laga": "लगा", "lagega": "लगेगा",
    "kis": "किस", "kisi": "किसी", "kise": "किसे", "jis": "जिस", "chahenge": "चाहेंगे", "chahengi": "चाहेंगी",
    "chahoge": "चाहोगे", "karwana": "करवाना", "karwani": "करवानी", "karenge": "करेंगे", "karungi": "करूँगी",
    "karunga": "करूँगा", "doon": "दूँ", "dun": "दूँ", "dungi": "दूँगी", "dunga": "दूँगा", "denge": "देंगे", "lenge": "लेंगे", "sakenge": "सकेंगे",
    "milna": "मिलना", "milne": "मिलने", "dikhana": "दिखाना", "dikhaana": "दिखाना", "bulaiye": "बुलाइए",
    "rukiye": "रुकिए", "ruko": "रुको", "kaha": "कहा", "kahiye": "कहिए", "samjha": "समझा", "samjhi": "समझी",
    "sunai": "सुनाई", "aawaz": "आवाज़", "awaaz": "आवाज़", "dobara": "दोबारा", "phirse": "फिरसे", "wapas": "वापस",
    "jagah": "जगह", "badle": "बदले", "badalna": "बदलना", "radd": "रद्द", "pakka": "पक्का", "yaad": "याद",
    "hamare": "हमारे", "hamari": "हमारी", "yahan": "यहाँ", "wahan": "वहाँ", "uske": "उसके", "uska": "उसका",
    "uski": "उसकी", "inka": "इनका", "inke": "इनके", "kitni": "कितनी", 
    # politeness and fillers
    "namaste": "नमस्ते", "namaskar": "नमस्कार", "shukriya": "शुक्रिया", "dhanyavaad": "धन्यवाद", "theek": "ठीक",
    "thik": "ठीक", "accha": "अच्छा", "achha": "अच्छा", "acha": "अच्छा", "achchha": "अच्छा", "bas": "बस",
    "zaroor": "ज़रूर", "bilkul": "बिल्कुल", "maaf": "माफ़", "kshama": "क्षमा", "kripya": "कृपया", "jaldi": "जल्दी",
    "ek": "एक", "zara": "ज़रा", "thoda": "थोड़ा", "thodi": "थोड़ी", "abhi": "अभी", "phir": "फिर",
    "fir": "फिर", "sab": "सब", "kuch": "कुछ", "koi": "कोई", "aisa": "ऐसा", "waisa": "वैसा", "sahi": "सही",
    "galat": "गलत", "dono": "दोनों", "pehle": "पहले", "baad": "बाद", "saath": "साथ", "liye": "लिए", "wala": "वाला",
    "wali": "वाली", "wale": "वाले", "khali": "खाली", "band": "बंद", "khula": "खुला", "khuli": "खुली",
    "upalabdh": "उपलब्ध", "naam": "नाम", "nambar": "नंबर",
    # time
    "aaj": "आज", "kal": "कल", "parso": "परसों", "parson": "परसों", "agle": "अगले", "agla": "अगला", "agli": "अगली",
    "pichhle": "पिछले", "subah": "सुबह", "dopahar": "दोपहर", "dopehar": "दोपहर", "shaam": "शाम", "raat": "रात",
    "baje": "बजे", "baj": "बज", "tarikh": "तारीख़", "taarikh": "तारीख़", "din": "दिन", "hafte": "हफ़्ते",
    "hafta": "हफ़्ता", "mahine": "महीने", "saade": "साढ़े", "sawa": "सवा", "pauney": "पौने", "paune": "पौने",
    "dhai": "ढाई", "derh": "डेढ़", "dedh": "डेढ़", "ghante": "घंटे", "ghanta": "घंटा", "samay": "समय",
    "waqt": "वक़्त", "somvar": "सोमवार", "mangalvar": "मंगलवार", "budhvar": "बुधवार", "guruvar": "गुरुवार",
    "shukravar": "शुक्रवार", "shanivar": "शनिवार", "ravivar": "रविवार", "itwaar": "इतवार", "itvaar": "इतवार",
    # numbers in Hindi words
    "shoonya": "शून्य", "do": "दो", "teen": "तीन", "chaar": "चार", "char": "चार",
    "paanch": "पाँच", "panch": "पाँच", "chhe": "छह", "chhah": "छह", "che": "छह", "saat": "सात", "aath": "आठ",
    "nau": "नौ", "das": "दस", "gyarah": "ग्यारह", "barah": "बारह", "baarah": "बारह", "terah": "तेरह",
    "chaudah": "चौदह", "pandrah": "पंद्रह", "solah": "सोलह", "satrah": "सत्रह",
    "athaarah": "अठारह", "atharah": "अठारह", "unnees": "उन्नीस", "unees": "उन्नीस", "bees": "बीस",
    "ikkees": "इक्कीस", "baees": "बाईस", "tees": "तीस", "pachaas": "पचास",
    # clinic words
    "sehat": "सेहत", "priya": "प्रिया", "sharma": "शर्मा", "iyer": "अय्यर", "khan": "ख़ान",
    "daktar": "डॉक्टर", "dawai": "दवाई", "dard": "दर्द", "bukhar": "बुख़ार",
    "bachche": "बच्चे", "bachcha": "बच्चा", "beta": "बेटा", "beti": "बेटी", "dant": "दाँत", "daant": "दाँत",
    "ilaaj": "इलाज", "jaanch": "जाँच", "mareez": "मरीज़", "pariwar": "परिवार", "ghar": "घर",
    "turant": "तुरंत", "jaayiye": "जाइए", "jaiye": "जाइए",
}

# Words that are also common English words. They count as Hindi only inside a sentence that
# already has an unambiguous Hindi word, so "Is the slot free?" stays English.
AMBIGUOUS: frozenset[str] = frozenset({
    "main", "me", "to", "is", "us", "the", "do", "hi", "ha", "de", "le", "sun", "band", "par", "pe",
    "char", "che", "ki", "ka", "ke", "ho", "ye", "na", "ja", "aa", "mat", "bas", "das", "din", "tum",
    "kar", "beta", "koi", "sab", "lag", "dekh", "mil", "rakh", "baat", "fir", "di", "wo", "se",
})

# Names written in Devanagari inside a Hinglish sentence, but never evidence that a sentence is
# Hindi: "Hi Priya, I'd like to see Dr. Sharma" is English, and reading its "the" as "थे" made
# the transcriber hear "three day after tomorrow" in a real run.
NAMES: frozenset[str] = frozenset({"sehat", "priya", "sharma", "iyer", "khan"})

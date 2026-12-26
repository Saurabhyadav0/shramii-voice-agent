"""Everything the agent says, in English and Hindi. Fixed text, so it never invents a promise."""

SLOT_NAMES = {
    "en": {"09-11": "9 to 11 am", "11-13": "11 am to 1 pm", "14-16": "2 to 4 pm", "16-18": "4 to 6 pm"},
    "hi": {"09-11": "सुबह 9 से 11", "11-13": "11 से 1 बजे", "14-16": "दोपहर 2 से 4", "16-18": "शाम 4 से 6"},
}

TEXT = {
    "en": {
        "greeting": "Hello {name}, this is the appliance repair service about your {appliance}, tomorrow {slot}.",
        "offer": "Hello {name}, a slot has opened for your {appliance} repair, tomorrow {slot}.",
        "menu": "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.",
        "wrong_key": "Sorry, that is not a valid choice.",
        "no_input": "Sorry, I did not get a reply.",
        "too_many_tries": "I could not get your choice. A colleague will contact you. Goodbye.",
        "confirmed": "Thank you, your visit is confirmed.",
        "cancelled": "Your visit is cancelled. There is no charge. Goodbye.",
        "reschedule": "Sure, let us find another time.",
        "ask_problem": "What is the problem with the appliance?",
        "ask_landmark": "What is a landmark near your address?",
        "ask_time_ok": "Does the booked time suit you?",
        "ask_slot": "Which time suits you tomorrow? Free: {slots}.",
        "pick_one": "I need one exact slot to book. Please choose: {slots}.",
        "slot_full": "Sorry, {slot} is full. Available: {slots}.",
        "none_free": "Sorry, there is no other free slot tomorrow. A colleague will contact you to fix a time.",
        "slot_changed": "Done, your visit is now {slot}.",
        "not_home": "No problem, I will not send a technician at that time.",
        "faq_unknown": "I do not have that information. I have passed your question to a colleague who will reply.",
        "hazard": "Please switch the appliance off at the mains, unplug it if that is safe, and do not use it. "
                  "I am passing this to a colleague right now as urgent.",
        "do_not_call": "Understood. We will not call you again. Sorry for the trouble.",
        "other_day": "I can only book tomorrow. A colleague will contact you to book {day}.",
        "handoff": "A colleague will contact you to finish this. Goodbye.",
        "goodbye": "Thank you. The technician will come tomorrow, {slot}. Goodbye.",
    },
    "hi": {
        "greeting": "नमस्ते {name}, अप्लायंस रिपेयर सर्विस से, कल {slot} आपके {appliance} की विज़िट के बारे में।",
        "offer": "नमस्ते {name}, आपके {appliance} की रिपेयर के लिए कल {slot} का समय खाली हुआ है।",
        "menu": "कल की विज़िट पक्की करने के लिए 1, रद्द करने के लिए 2, समय बदलने के लिए 3 दबाएँ।",
        "wrong_key": "माफ़ कीजिए, यह सही विकल्प नहीं है।",
        "no_input": "माफ़ कीजिए, आपका जवाब नहीं मिला।",
        "too_many_tries": "आपका विकल्प समझ नहीं आया। हमारे साथी आपसे संपर्क करेंगे। नमस्ते।",
        "confirmed": "धन्यवाद, आपकी विज़िट पक्की है।",
        "cancelled": "आपकी विज़िट रद्द कर दी गई है। कोई शुल्क नहीं है। नमस्ते।",
        "reschedule": "ज़रूर, दूसरा समय देखते हैं।",
        "ask_problem": "मशीन में क्या दिक्कत है?",
        "ask_landmark": "आपके घर के पास कौन सी जानी-पहचानी जगह है?",
        "ask_time_ok": "क्या तय समय ठीक है?",
        "ask_slot": "कल कौन सा समय ठीक रहेगा? खाली समय: {slots}।",
        "pick_one": "बुक करने के लिए एक पक्का समय चाहिए। कृपया चुनें: {slots}।",
        "slot_full": "माफ़ कीजिए, {slot} का समय भर चुका है। उपलब्ध: {slots}।",
        "none_free": "माफ़ कीजिए, कल कोई और समय खाली नहीं है। हमारे साथी समय तय करने के लिए संपर्क करेंगे।",
        "slot_changed": "हो गया, आपकी विज़िट अब {slot} है।",
        "not_home": "कोई बात नहीं, उस समय टेक्नीशियन नहीं भेजेंगे।",
        "faq_unknown": "यह जानकारी मेरे पास नहीं है। आपका सवाल साथी को भेज दिया है, वे जवाब देंगे।",
        "hazard": "कृपया मशीन का मेन स्विच बंद करें, सुरक्षित हो तो प्लग निकाल दें, और उसे इस्तेमाल न करें। "
                  "मैं इसे अभी ज़रूरी मामले के रूप में साथी को भेज रही हूँ।",
        "do_not_call": "ठीक है, हम आपको दोबारा कॉल नहीं करेंगे। असुविधा के लिए माफ़ी।",
        "other_day": "मैं सिर्फ़ कल का समय बुक कर सकती हूँ। {day} के लिए हमारे साथी संपर्क करेंगे।",
        "handoff": "हमारे साथी इसे पूरा करने के लिए आपसे संपर्क करेंगे। नमस्ते।",
        "goodbye": "धन्यवाद। टेक्नीशियन कल {slot} आएंगे। नमस्ते।",
    },
}


def text(language: str, key: str, **values) -> str:
    """Look up a message. Slot ids in slot= and slots= become spoken times."""
    names = SLOT_NAMES[language]
    if "slot" in values:
        values["slot"] = names.get(values["slot"], values["slot"])
    if "slots" in values:
        values["slots"] = ", ".join(names[s] for s in values["slots"])
    return TEXT[language][key].format(**values)

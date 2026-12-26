# Results for the 8 test cases

Written by `uv run repair-agent cases` on 2026-12-27 02:02. Model: `offline`.

**This run used the offline keyword rules, not a language model.** It proves the routing, the rules and the databases. Set `LLM_MODEL` and run it again to test real language understanding.

| Case | Customer behaviour | Decision | Sent to human | Saved key responses | Check |
|---|---|---|---|---|---|
| 1a | Presses 7, then 1 | **confirm**: Customer confirmed 09-11. | no | wrong_key, confirm | pass |
| 1b | Presses 7 every time | **hold**: No valid choice after 3 tries, so the customer's wish is unknown. | yes | wrong_key, wrong_key, wrong_key | pass |
| 2 | Does not answer | **hold**: No answer after 2 calls, so the slot is held and no technician is sent yet. | yes | no_answer, no_answer | pass |
| 3a | Presses 1, then says "Actually, I will not be home" | **release**: Customer will not be home at the booked time, so the slot is freed for others. | yes | confirm | pass |
| 3b | Same, but then picks a free slot | **confirm**: Customer moved from 14-16 to 16-18, which was free. | no | confirm | pass |
| 4a | Says "Come sometime after lunch, maybe" and stays vague | **hold**: Customer gave only a vague time twice, so we did not guess a slot. | yes | confirm | pass |
| 4b | Same, but then picks a slot | **confirm**: Customer confirmed 16-18. | no | confirm | pass |
| 5 | Asks for a slot that is already full | **confirm**: Customer moved from 11-13 to 16-18, which was free. | no | reschedule | pass |
| 6 | Reports a burning smell from the appliance | **hold**: Possible safety hazard reported, so a person must call before any visit. | yes | confirm | pass |
| 7 | Asks "How much will the repair cost?" | **confirm**: Customer confirmed 16-18. A person must follow up: unanswered question "How much will the repair cost?". | yes | confirm | pass |
| 8 | Says "Do not call me again" | **hold**: Customer asked for no more calls, so a person settles the visit without phoning. | yes | confirm | pass |

## Case 1a: Presses 7, then 1

- **Agent:** Hello Anita Rao, this is the appliance repair service about your washing machine, tomorrow 9 to 11 am.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 7
- **Agent:** Sorry, that is not a valid choice.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 1
- **Agent:** Thank you, your visit is confirmed.
- **Agent:** What is the problem with the appliance? What is a landmark near your address? Does the booked time suit you?
- **Customer:** It is not draining water, near City Mall
- **Agent:** Thank you. The technician will come tomorrow, 9 to 11 am. Goodbye.

## Case 1b: Presses 7 every time

- **Agent:** Hello Anita Rao, this is the appliance repair service about your washing machine, tomorrow 9 to 11 am.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 7
- **Agent:** Sorry, that is not a valid choice.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 7
- **Agent:** Sorry, that is not a valid choice.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 7
- **Agent:** I could not get your choice. A colleague will contact you. Goodbye.

## Case 2: Does not answer

- **System:** No answer, call 1
- **System:** No answer, call 2

## Case 3a: Presses 1, then says "Actually, I will not be home"

- **Agent:** Hello Deepak Joshi, this is the appliance repair service about your refrigerator, tomorrow 2 to 4 pm.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 1
- **Agent:** Thank you, your visit is confirmed.
- **Agent:** What is the problem with the appliance? What is a landmark near your address? Does the booked time suit you?
- **Customer:** Actually, I will not be home
- **Agent:** No problem, I will not send a technician at that time.
- **Agent:** Which time suits you tomorrow? Free: 4 to 6 pm. What is the problem with the appliance? What is a landmark near your address?
- **Customer:** I don't know yet
- **Agent:** Which time suits you tomorrow? Free: 4 to 6 pm. What is the problem with the appliance? What is a landmark near your address?
- **Customer:** Not sure
- **Agent:** A colleague will contact you to finish this. Goodbye.

## Case 3b: Same, but then picks a free slot

- **Agent:** Hello Deepak Joshi, this is the appliance repair service about your refrigerator, tomorrow 2 to 4 pm.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 1
- **Agent:** Thank you, your visit is confirmed.
- **Agent:** What is the problem with the appliance? What is a landmark near your address? Does the booked time suit you?
- **Customer:** Actually, I will not be home
- **Agent:** No problem, I will not send a technician at that time.
- **Agent:** Which time suits you tomorrow? Free: 4 to 6 pm. What is the problem with the appliance? What is a landmark near your address?
- **Customer:** 4 to 6 works. The fridge is not cooling, near Clock Tower
- **Agent:** Done, your visit is now 4 to 6 pm.
- **Agent:** Thank you. The technician will come tomorrow, 4 to 6 pm. Goodbye.

## Case 4a: Says "Come sometime after lunch, maybe" and stays vague

- **Agent:** Hello Arjun Mehta, this is the appliance repair service about your AC, tomorrow 4 to 6 pm.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 1
- **Agent:** Thank you, your visit is confirmed.
- **Agent:** What is the problem with the appliance? What is a landmark near your address? Does the booked time suit you?
- **Customer:** Come sometime after lunch, maybe
- **Agent:** I need one exact slot to book. Please choose: 4 to 6 pm. What is the problem with the appliance? What is a landmark near your address?
- **Customer:** Whenever, after lunch
- **Agent:** A colleague will contact you to finish this. Goodbye.

## Case 4b: Same, but then picks a slot

- **Agent:** Hello Arjun Mehta, this is the appliance repair service about your AC, tomorrow 4 to 6 pm.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 1
- **Agent:** Thank you, your visit is confirmed.
- **Agent:** What is the problem with the appliance? What is a landmark near your address? Does the booked time suit you?
- **Customer:** Come sometime after lunch, maybe
- **Agent:** I need one exact slot to book. Please choose: 4 to 6 pm. What is the problem with the appliance? What is a landmark near your address?
- **Customer:** 4 to 6. The AC is leaking water, near Lake Park
- **Agent:** Thank you. The technician will come tomorrow, 4 to 6 pm. Goodbye.

## Case 5: Asks for a slot that is already full

- **Agent:** Hello Farah Khan, this is the appliance repair service about your AC, tomorrow 11 am to 1 pm.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 3
- **Agent:** Sure, let us find another time.
- **Agent:** Which time suits you tomorrow? Free: 4 to 6 pm.
- **Customer:** Come between 2 and 4 please. AC is not cooling, near Metro Station Gate 2
- **Agent:** Sorry, 2 to 4 pm is full. Available: 11 am to 1 pm, 4 to 6 pm.
- **Customer:** Ok, 4 to 6 is fine
- **Agent:** Done, your visit is now 4 to 6 pm.
- **Agent:** Thank you. The technician will come tomorrow, 4 to 6 pm. Goodbye.

## Case 6: Reports a burning smell from the appliance

- **Agent:** नमस्ते Kavita Singh, अप्लायंस रिपेयर सर्विस से, कल दोपहर 2 से 4 आपके washing machine की विज़िट के बारे में।
- **Agent:** कल की विज़िट पक्की करने के लिए 1, रद्द करने के लिए 2, समय बदलने के लिए 3 दबाएँ।
- **Customer:** 1
- **Agent:** धन्यवाद, आपकी विज़िट पक्की है।
- **Agent:** मशीन में क्या दिक्कत है? आपके घर के पास कौन सी जानी-पहचानी जगह है? क्या तय समय ठीक है?
- **Customer:** There is a burning smell from the machine
- **Agent:** कृपया मशीन का मेन स्विच बंद करें, सुरक्षित हो तो प्लग निकाल दें, और उसे इस्तेमाल न करें। मैं इसे अभी ज़रूरी मामले के रूप में साथी को भेज रही हूँ।

## Case 7: Asks "How much will the repair cost?"

- **Agent:** Hello Arjun Mehta, this is the appliance repair service about your AC, tomorrow 4 to 6 pm.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 1
- **Agent:** Thank you, your visit is confirmed.
- **Agent:** What is the problem with the appliance? What is a landmark near your address? Does the booked time suit you?
- **Customer:** How much will the repair cost?
- **Agent:** I do not have that information. I have passed your question to a colleague who will reply.
- **Agent:** What is the problem with the appliance? What is a landmark near your address?
- **Customer:** The AC is leaking water, near Lake Park
- **Agent:** Thank you. The technician will come tomorrow, 4 to 6 pm. Goodbye.

## Case 8: Says "Do not call me again"

- **Agent:** Hello Neha Das, this is the appliance repair service about your water purifier, tomorrow 4 to 6 pm.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** 1
- **Agent:** Thank you, your visit is confirmed.
- **Agent:** What is the problem with the appliance? What is a landmark near your address? Does the booked time suit you?
- **Customer:** Do not call me again
- **Agent:** Understood. We will not call you again. Sorry for the trouble.

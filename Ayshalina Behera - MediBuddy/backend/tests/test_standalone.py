import unittest
from app.services.intent import classify_intent
from app.services.sarvam import generate_regional_prompt


class TestMediBuddyStandalone(unittest.TestCase):

    def test_hindi_intent_taken(self):
        result = classify_intent("Haan dawa le li hai")
        self.assertEqual(result["intent"], "TAKEN")
        self.assertEqual(result["action"], "MARK_COMPLETED")

    def test_hindi_intent_snooze(self):
        result = classify_intent("Baad mein lunga 15 minute baad")
        self.assertEqual(result["intent"], "SNOOZE")
        self.assertEqual(result["action"], "SCHEDULE_RETRY_15M")

    def test_hindi_intent_help(self):
        result = classify_intent("Mujhe bohot chakkar aa rahe hain doctor ko phone karo")
        self.assertEqual(result["intent"], "HELP")
        self.assertEqual(result["action"], "ESCALATE_CAREGIVER")

    def test_marathi_intent(self):
        res1 = classify_intent("Aata ghetli me goli")
        self.assertEqual(res1["intent"], "TAKEN")

        res2 = classify_intent("Nantar ghein thoda thamb")
        self.assertEqual(res2["intent"], "SNOOZE")

        res3 = classify_intent("Mala tras hoto ahe")
        self.assertEqual(res3["intent"], "HELP")

    def test_gujarati_intent(self):
        res1 = classify_intent("Dava lai lidhi chhe")
        self.assertEqual(res1["intent"], "TAKEN")

        res2 = classify_intent("Pachi lais")
        self.assertEqual(res2["intent"], "SNOOZE")

    def test_english_intent(self):
        res1 = classify_intent("Yes, already taken")
        self.assertEqual(res1["intent"], "TAKEN")

        res2 = classify_intent("Remind me later in 15 minutes")
        self.assertEqual(res2["intent"], "SNOOZE")

        res3 = classify_intent("Emergency, severe chest pain")
        self.assertEqual(res3["intent"], "HELP")

    def test_prompts(self):
        mr = generate_regional_prompt("Aaji", "BP chi goli", "nashta zalyavar", "mr-IN")
        self.assertIn("Aaji", mr)
        self.assertIn("BP chi goli", mr)
        self.assertIn("Namaskar", mr)

        hi = generate_regional_prompt("Bauji", "Sugar Tablet", "khana khane ke baad", "hi-IN")
        self.assertIn("Bauji", hi)
        self.assertIn("Namaste", hi)


if __name__ == "__main__":
    unittest.main()

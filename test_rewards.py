import unittest
import rewards
from gemini import Problem

TASKS = {k: dict(question=q, level=l, exam="ОГЭ", subject="Физика", topic="Механика")
         for k, q, l in [("a","1?","Простой"), ("b","2?","Сложный"), ("copy"," 1? ","Простой")]}
def tries(*items):
    return [dict(task=t, correct=c, time=0) for t, c in items]

class RewardsTest(unittest.TestCase):
    def test_points_once_and_half_after_mistake(self):
        self.assertEqual(rewards.earned(tries(("a",True),("a",True),("copy",True)), TASKS), 10)
        self.assertEqual(rewards.earned(tries(("b",False),("b",True)), TASKS), 17)

    def test_no_double_charge_and_history_kept(self):
        profile = dict(attempts=tries(("b",True)))
        for _ in range(2):
            result = rewards.change({"item":"frame-mint"}, profile, TASKS)
        self.assertEqual(result["balance"], 5)
        self.assertEqual(len(profile["attempts"]), 1)

    def test_not_enough_points(self):
        with self.assertRaises(Problem):
            rewards.change({"item":"frame-gold"}, dict(attempts=[]), TASKS)

if __name__ == "__main__":
    unittest.main()

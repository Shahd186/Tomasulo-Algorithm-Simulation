"""Unit tests for the simulator core (member A).  Run from the repository root:

    python -m unittest discover -s "Source Code" -v

Each expected timing table was traced BY HAND from the rules in simulator.py before the
simulator was run.  Row format: (issue, exec_start, exec_end, write, commit).
"""
import os
import unittest

from parser import parse_data, parse_program
from simulator import Simulator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(asm, data=None, regs=None):
    return Simulator(parse_program(asm, 0), 0, data, regs).run()


def rows(snap):
    return [(r["issue"], r["exec_start"], r["exec_end"], r["write"], r["commit"])
            for r in snap["timeline"]]


class TestAlu(unittest.TestCase):
    def test_raw_chain_with_long_mul(self):
        snap = run("ADD R1, R2, R3\nMUL R4, R1, R1\nSUB R5, R4, R2\nNOR R6, R2, R3\nADD R7, R6, R6",
                   regs={2: 3, 3: 5})
        self.assertEqual(rows(snap), [(1, 2, 3, 4, 5), (2, 5, 16, 17, 18), (3, 18, 19, 20, 21),
                                      (4, 5, 5, 6, 22), (5, 7, 8, 9, 23)])
        self.assertEqual(snap["regs"], [0, 8, 3, 5, 64, 61, 0xFFF8, 0xFFF0])
        self.assertEqual((snap["stats"]["cycles"], snap["stats"]["committed"]), (23, 5))
        self.assertTrue(all(t is None for t in snap["reg_status"].values()))

    def test_cdb_conflict_oldest_wins(self):
        snap = run("ADD R1, R2, R3\nNOR R4, R2, R3", regs={2: 3, 3: 5})
        self.assertEqual(rows(snap), [(1, 2, 3, 4, 5), (2, 3, 3, 5, 6)])   # NOR waits for the bus

    def test_r0_is_never_written(self):
        snap = run("ADD R0, R2, R3\nADD R4, R0, R2", regs={2: 3, 3: 5})
        self.assertEqual((snap["regs"][0], snap["regs"][4]), (0, 3))

    def test_rs_full_stalls_issue(self):          # two ADD/SUB stations: 3rd ADD waits for a free one
        snap = run("ADD R4, R2, R3\nADD R5, R2, R3\nADD R6, R2, R3", regs={2: 1, 3: 1})
        self.assertEqual([r[0] for r in rows(snap)], [1, 2, 5])

    def test_rob_full_stalls_issue(self):         # the 9th instruction issues the cycle after the MUL commits
        snap = run("MUL R1, R2, R3" + "\nADD R4, R2, R3" * 8, regs={2: 3, 3: 5})
        self.assertEqual(rows(snap)[0], (1, 2, 13, 14, 15))
        self.assertEqual([r[0] for r in rows(snap)], [1, 2, 3, 6, 7, 10, 11, 14, 16])

    def test_operand_taken_from_rob_in_issue_cycle(self):   # ADD R1 writes in 4; the consumer issues in 4
        snap = run("ADD R1, R2, R3\nNOR R4, R2, R3\nMUL R5, R2, R3\nADD R6, R1, R1", regs={2: 3, 3: 5})
        self.assertEqual(rows(snap)[3], (4, 5, 6, 7, 18))
        self.assertEqual(snap["regs"][6], 16)

    def test_waw_younger_writer_keeps_the_tag(self):
        snap = run("MUL R1, R2, R3\nADD R1, R2, R2\nADD R4, R1, R0", regs={2: 3, 3: 5})
        self.assertEqual(rows(snap), [(1, 2, 13, 14, 15), (2, 3, 4, 5, 16), (3, 6, 7, 8, 17)])
        self.assertEqual((snap["regs"][1], snap["regs"][4]), (6, 6))
        self.assertIsNone(snap["reg_status"]["R1"])

    def test_sixteen_bit_wraparound(self):
        snap = run("SUB R1, R2, R3\nMUL R4, R1, R1\nADD R5, R1, R4", regs={2: 3, 3: 5})
        # 3-5 wraps, 0xFFFE * 0xFFFE keeps its low 16 bits, 0xFFFE + 4 wraps
        self.assertEqual([snap["regs"][i] for i in (1, 4, 5)], [0xFFFE, 4, 2])


class TestMemory(unittest.TestCase):
    def test_load_latency_and_raw(self):
        snap = run("LOAD R1, 10(R0)\nADD R2, R1, R1", data={10: 7})
        self.assertEqual(rows(snap), [(1, 2, 5, 6, 7), (2, 7, 8, 9, 10)])
        self.assertEqual(snap["regs"][1:3], [7, 14])

    def test_load_waits_for_store_to_same_address(self):
        # STORE commits in two cycles (8-9); the LOAD may only read memory afterwards.
        snap = run("ADD R1, R2, R3\nSTORE R1, 5(R0)\nLOAD R4, 5(R0)", regs={2: 3, 3: 5})
        self.assertEqual(rows(snap), [(1, 2, 3, 4, 5), (2, 5, 6, 7, 9), (3, 4, 11, 12, 13)])
        self.assertEqual((snap["regs"][4], snap["memory"][5]), (8, 8))

    def test_load_to_other_address_passes_the_store(self):
        # Blocked only until the store's address is known (cycle 6), then reads in 7-8.
        snap = run("ADD R1, R2, R3\nSTORE R1, 5(R0)\nLOAD R4, 6(R0)", data={6: 77}, regs={2: 3, 3: 5})
        self.assertEqual(rows(snap)[2], (3, 4, 8, 9, 10))
        self.assertEqual(snap["regs"][4], 77)


class TestControl(unittest.TestCase):
    def test_not_taken_beq_is_predicted_correctly(self):
        snap = run("BEQ R2, R3, 4\nADD R1, R2, R3", regs={2: 3, 3: 5})
        self.assertEqual(rows(snap), [(1, 2, 2, 3, 4), (2, 3, 4, 5, 6)])
        self.assertEqual((snap["stats"]["branches"], snap["stats"]["mispredictions"]), (1, 0))

    def test_taken_beq_flushes_wrong_path(self):
        snap = run("BEQ R0, R0, 2\nADD R1, R2, R3\nADD R1, R2, R2\nADD R4, R2, R3", regs={2: 3, 3: 5})
        self.assertEqual(rows(snap), [(1, 2, 2, 3, 4), (2, 3, None, None, None),
                                      (3, None, None, None, None), (5, 6, 7, 8, 9)])
        self.assertEqual([r["flushed"] for r in snap["timeline"]], [False, True, True, False])
        self.assertEqual(snap["regs"][1:5:3], [0, 8])             # wrong-path writes never commit
        self.assertEqual(snap["stats"]["mispredict_pct"], 100.0)

    def test_call_ret_and_flush_of_wrong_path_return(self):
        # CALL -> NOR -> RET -> ADD, then a taken BEQ exits; the wrong path (addresses 3-5,
        # including a RET that redirects back to 1) is flushed.
        snap = run("CALL 3\nADD R2, R3, R3\nBEQ R0, R0, 4\nADD R6, R3, R3\nNOR R4, R3, R3\nRET",
                   regs={3: 5})
        self.assertEqual(rows(snap)[:5], [(1, 2, 2, 3, 4), (4, 5, 5, 6, 7), (5, 6, 6, 7, 8),
                                          (8, 9, 10, 11, 12), (9, 10, 10, 12, 13)])
        self.assertEqual([r["flushed"] for r in snap["timeline"]], [False] * 5 + [True] * 3)
        self.assertEqual(snap["regs"][1:5], [1, 10, 5, 0xFFFA])
        self.assertEqual(snap["regs"][6], 0)
        self.assertEqual((snap["stats"]["cycles"], snap["stats"]["committed"]), (13, 5))


class TestStepping(unittest.TestCase):
    PROGRAM = "ADD R1, R2, R3\nMUL R4, R1, R1\nBEQ R4, R4, 1\nSUB R5, R4, R2"

    def sim(self):
        return Simulator(parse_program(self.PROGRAM, 0), 0, {}, {2: 3, 3: 5})

    def test_step_back_restores_exactly(self):
        sim = self.sim()
        for _ in range(7):
            sim.step()
        before = sim.snapshot()
        sim.step(), sim.step(), sim.step_back(), sim.step_back()
        self.assertEqual(sim.snapshot(), before)
        self.assertEqual(sim.run(), self.sim().run())

    def test_reset_and_snapshot_shape(self):
        sim = self.sim()
        sim.run()
        snap = sim.reset()
        self.assertEqual((snap["cycle"], snap["regs"][2], snap["timeline"]), (0, 3, []))
        snap = sim.step()
        self.assertEqual((len(snap["rs"]), len(snap["rob"])), (10, 8))
        self.assertTrue(snap["rob"][0]["head"] and snap["rob"][1]["tail"])


@unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "Test")), "Test folder not found")
class TestProvidedPrograms(unittest.TestCase):
    """The three test programs and the expected results hand-derived for them (Test/expected_*.txt)."""

    def run_program(self, name):
        with open(os.path.join(ROOT, "Test", name + ".asm")) as f:
            program = parse_program(f.read(), 0)
        with open(os.path.join(ROOT, "Test", name + ".txt")) as f:
            data = parse_data(f.read())
        return Simulator(program, 0, data).run()

    def test_prog1_alu(self):
        snap = self.run_program("prog1_alu")
        self.assertEqual(snap["regs"], [0, 14, 65535, 16, 65535, 7, 8, 15])
        self.assertEqual((snap["stats"]["cycles"], snap["stats"]["committed"]), (25, 11))

    def test_prog2_loop(self):
        snap = self.run_program("prog2_loop")
        s = snap["stats"]
        self.assertEqual((s["committed"], s["branches"], s["mispredictions"]), (36, 11, 6))
        self.assertEqual((snap["memory"][3], snap["regs"][2:7]), (30, [30, 1, 0, 15, 10]))

    def test_prog3_call_mem(self):
        snap = self.run_program("prog3_call_mem")
        s = snap["stats"]
        self.assertEqual((s["committed"], s["branches"], s["mispredictions"]), (6, 1, 1))
        self.assertEqual((snap["regs"], snap["memory"][12]), ([0, 1, 65535, 65535, 0, 0, 0, 0], 65535))


if __name__ == "__main__":
    unittest.main()

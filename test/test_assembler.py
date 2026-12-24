"""Golden encodings and loader order are independent of RTL simulation."""
from pathlib import Path
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from asm import assemble, commands
from examples import generated


class Assembler(unittest.TestCase):
    def test_golden(self):
        self.assertEqual(assemble('''HALT
            bit: pin 7 z @4096
            out 1 msb od
            in 3 lsb
            imm 0x87
            count 8
            loop bit
            jmp 0
            if 7 1 bit
            wait 4 1 256
            load 15
            save 7
            delay @2
            bus 255
            late 31 bit'''),
            [0, 0x1fff17, 0x200019, 0x300003, 0x400087, 0x500008, 0x600001,
             0x700000, 0x8003c1, 0x90ff0c, 0xa0000f, 0xb00007, 0xc00100,
             0xd000ff, 0xe01f01])

    def test_reject(self):
        for source in ('', '#empty', 'halt\n'*65, 'a: halt\na: halt', 'jmp end\nend:',
                       'jmp nowhere', 'loop -1', 'pin 8 z', 'pin 1 2', 'count 0', 'out 1 msb',
                       'delay @0', 'delay @4097', 'in 0 bad', 'bus 256', 'load 16', 'wait 1 0 0',
                       'if 0 1 0 @2', 'late 4096 0', 'halt @1', 'imm -1', 'bogus'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                assemble(source)

    def test_loader(self):
        self.assertEqual(list(commands([0x123456], [0xab])),
                         [0x80, 0x11, 0x92, 0x13, 0x94, 0x15, 0x96, 0x20, 0xbb, 0x4a, 0xd0])
        for words, values in [([-1], []), ([1 << 24], []), ([0], [256]), ([0], [0]*17)]:
            with self.assertRaises(ValueError):
                list(commands(words, values))

    def test_examples(self):
        for name, source in generated():
            self.assertEqual((ROOT/'programs'/(name+'.asm')).read_text(), source)
        for path in (ROOT/'programs').glob('*.asm'):
            self.assertLessEqual(len(assemble(path.read_text())), 64)


if __name__ == '__main__':
    unittest.main()

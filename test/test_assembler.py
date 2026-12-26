import unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import omega as om
import demo

class TestAssembly(unittest.TestCase):
    def test_binary(self):
        for word in range(65536):
            line=om.disassemble(word)
            self.assertEqual(om.encode(line.split(),{},256),word,line)
    def test_firmware(self):
        for file in sorted((ROOT/'firmware').glob('*.asm')):
            words=om.assemble(file.read_text())
            self.assertEqual(om.assemble('\n'.join(map(om.disassemble,words))),words,file.name)
        for name in ('bridge','uart','audit','burst'):
            stream=om.image(*demo.demo(name))
            self.assertEqual(stream[-2],om.frame('seal',data=om.crc32(stream[:-2])))
            self.assertEqual(stream[-1]&15,{'bridge':7,'uart':1,'audit':15,'burst':15}[name])
    def test_bounds(self):
        for bad in ('', 'halt\n'*257, 'count 0', 'pin 14 high', 'in 16 msb', 'loop 1',
                    'jmp nowhere', 'wait 0 0 17', 'scale 13', 'adapt 7', 'pin 0 low @65',
                    'a: nop\na: halt','after 256','word -1','delay 4097','tick 0'):
            with self.assertRaises(ValueError,msg=bad):
                om.assemble(bad)
        self.assertEqual(len(om.assemble('nop\n'*255+'jmp 255')),256)
    def test_wire(self):
        self.assertEqual(om.frame('cfg',3,33,0x12345678),0x2c2112345678)
        self.assertEqual(om.pin(1,'od',100,2,3),0x320645)
        self.assertEqual(om.crc32([0xffffffffffff]),0xff48647d)
        self.assertEqual((ROOT/'src/isa.vh').read_text(),om.definitions())
if __name__=='__main__':
    unittest.main()

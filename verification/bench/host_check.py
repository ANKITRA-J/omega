"""Host tests only. These never open a device and do not count as board tests."""
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
import arty_link
from endurance import BAUDS, run


class HostCheck(unittest.TestCase):
    def test_expected(self):
        self.assertEqual(arty_link.expected(arty_link.DATA,True),(0xd1f173d7,0x67b0b9e0))
        self.assertEqual(arty_link.expected(arty_link.DATA,False),(0xd1f173d7,0xd1f173d7))
        self.assertEqual(len(arty_link.frames()),142)

    def test_journal(self):
        def exchange(x,inject,baud):
            return (0x90,*arty_link.expected(x,inject))
        log=io.StringIO()
        run(exchange,log,len(BAUDS),BAUDS,111,{'board':'test-double'})
        rows=list(map(json.loads,log.getvalue().splitlines()))
        self.assertEqual(rows[-1]['completed_bursts'],3*len(BAUDS))
        for k,baud in enumerate(BAUDS):
            group=rows[1+3*k:4+3*k]
            self.assertEqual([r['mode'] for r in group],['clean','flip19','recovery'])
            self.assertEqual({r['baud'] for r in group},{baud})
            self.assertEqual(len({r['data'] for r in group}),1)

    def test_failure(self):
        def missing_inversion(x,inject,baud):
            return (0x10,*arty_link.expected(x,False))
        log=io.StringIO()
        with self.assertRaises(RuntimeError):
            run(missing_inversion,log,2,[115200],10,{})
        err=json.loads(log.getvalue().splitlines()[-1])
        self.assertEqual((err['event'],err['mode'],err['completed_bursts']),('failed','flip19',1))

    def test_spi(self):
        gpio,serial,spi=MagicMock(),MagicMock(),MagicMock()
        arm,flag=MagicMock(),MagicMock()
        arm.__enter__.return_value=arm
        flag.__enter__.return_value=flag
        gpio.DigitalOutputDevice.side_effect=[arm,flag]
        link=spi.SpiDev.return_value
        uart=serial.Serial.return_value.__enter__.return_value
        uart.write.return_value=10
        # One signature and a 32-bit result per transaction. Each status or
        # CRC read needs a NOP to collect the reply.
        response=[0]*142+[0,16,0,0xd1f173d7,0,0x67b0b9e0]
        link.xfer2.side_effect=[b'OM'+x.to_bytes(4,'big') for x in response]+[bytes(6)]
        with patch.dict('sys.modules',gpiozero=gpio,serial=serial,spidev=spi),patch.object(arty_link,'sleep'):
            with arty_link.open_link('dummy') as exchange:
                result=exchange(arty_link.DATA,True)
                arty_link.validate(arty_link.DATA,True,result)
                self.assertEqual(link.xfer2.call_count,148)
                uart.write.assert_called_once_with(b'\x55\x55'+arty_link.DATA)
                with self.assertRaises(RuntimeError):
                    exchange(arty_link.DATA,False)
                self.assertEqual(arm.method_calls[-1][0],'off')
        link.close.assert_called_once()
        flag.off.assert_called_once()


if __name__=='__main__':
    unittest.main(verbosity=2)

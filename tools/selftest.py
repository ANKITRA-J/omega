"""Generate the FPGA demo's synchronous boot ROM from the actual firmware."""
from pathlib import Path
from demo import demo
from omega import frame, image

def write_boot(root):
    root.mkdir(exist_ok=True, parents=True)
    boot = [frame('abort')] + image(*demo('burst'))
    # A READ schedules the *next* response. Finish with a NOP.
    stream = boot + [frame('read'),frame('read',2,7),frame('read',3,7),frame('nop')]
    if len(stream)>256:
        raise ValueError('FPGA loader needs a larger ROM')
    lines = [f"localparam [7:0] LAST_LOAD = 8'd{len(boot)-1};",
             "reg [47:0] word;", "always @(posedge clk) case (address)"]
    lines += [f"  8'd{i}: word <= 48'h{w:012x};" for i,w in enumerate(stream)]
    lines += ["  default: word <= 0;", "endcase"]
    (root/'boot.vh').write_text('\n'.join(lines)+'\n')


if __name__ == '__main__':
    write_boot(Path(__file__).resolve().parents[1] / 'build')

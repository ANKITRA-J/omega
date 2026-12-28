# Digilent Arty A7-35T. JA1-4 SPI0 CE0, JA7 arm (BCM19), JA8 select (BCM21).
set_property -dict { PACKAGE_PIN E3 IOSTANDARD LVCMOS33 } [get_ports { clk100 }];
create_clock -period 10.000 [get_ports { clk100 }];
set_property -dict { PACKAGE_PIN G13 IOSTANDARD LVCMOS33 PULLTYPE PULLUP } [get_ports { cs_n }];
set_property -dict { PACKAGE_PIN B11 IOSTANDARD LVCMOS33 } [get_ports { mosi }];
set_property -dict { PACKAGE_PIN A11 IOSTANDARD LVCMOS33 } [get_ports { miso }];
set_property -dict { PACKAGE_PIN D12 IOSTANDARD LVCMOS33 } [get_ports { sclk }];
set_property -dict { PACKAGE_PIN D13 IOSTANDARD LVCMOS33 PULLTYPE PULLDOWN } [get_ports { arm }];
set_property -dict { PACKAGE_PIN B18 IOSTANDARD LVCMOS33 PULLTYPE PULLDOWN } [get_ports { sel }];
set_property -dict { PACKAGE_PIN H5 IOSTANDARD LVCMOS33 } [get_ports { led[0] }];
set_property -dict { PACKAGE_PIN J5 IOSTANDARD LVCMOS33 } [get_ports { led[1] }];
set_property -dict { PACKAGE_PIN T9 IOSTANDARD LVCMOS33 } [get_ports { led[2] }];
set_property -dict { PACKAGE_PIN T10 IOSTANDARD LVCMOS33 } [get_ports { led[3] }];

set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um
define_corners nom_fast_1p32V_m40C
read_liberty -corner nom_fast_1p32V_m40C "/tmp/omega-route.e6p5hr15/pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_fast_1p32V_m40C.lib"
read_liberty -corner nom_fast_1p32V_m40C "/tmp/omega-route.e6p5hr15/pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/lib/sg13cmos5l_io_fast_1p32V_3p6V_m40C.lib"
read_liberty -corner nom_fast_1p32V_m40C "/tmp/omega-route.e6p5hr15/pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_256x16_c2_bm_bist_fast_1p32V_m55C.lib"
read_liberty -corner nom_fast_1p32V_m40C "/tmp/omega-route.e6p5hr15/pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x32_c2_bm_bist_fast_1p32V_m55C.lib"
read_verilog "/Users/aayush/Downloads/jane street tiny tapeout/js-tp-omega/build/physical/final/nl/tt_um_ankitraj_interval.nl.v"
link_design tt_um_ankitraj_interval
read_spef "/Users/aayush/Downloads/jane street tiny tapeout/js-tp-omega/build/physical/final/spef/tt_um_ankitraj_interval.nom.spef"
read_sdc /tmp/omega-route.e6p5hr15/phase1d2/runs/bridge360/13-openroad-stapostpnr/nom_fast_1p32V_m40C/resolved.sdc
puts "=== BASELINE (5% derate, 0.250ns setup & hold unc) ==="
report_wns -max -digits 6
report_wns -min -digits 6
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
puts "=== NATHAN YARDSTICK (5% derate, 0.250ns setup unc, 0.100ns hold unc) ==="
set_clock_uncertainty -hold 0.100 [get_clocks {clk}]
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
puts "=== NO DERATE (0% derate, 0.250ns setup & hold unc) ==="
reset_timing_derate
set_clock_uncertainty 0.250 [get_clocks {clk}]
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
exit

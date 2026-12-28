set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um
define_corners nom_slow_1p08V_125C
read_liberty -corner nom_slow_1p08V_125C "/tmp/omega-route.e6p5hr15/pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_slow_1p08V_125C.lib"
read_liberty -corner nom_slow_1p08V_125C "/tmp/omega-route.e6p5hr15/pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/lib/sg13cmos5l_io_slow_1p08V_3p0V_125C.lib"
read_liberty -corner nom_slow_1p08V_125C "/tmp/omega-route.e6p5hr15/pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_256x16_c2_bm_bist_slow_1p08V_125C.lib"
read_liberty -corner nom_slow_1p08V_125C "/tmp/omega-route.e6p5hr15/pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x32_c2_bm_bist_slow_1p08V_125C.lib"
read_verilog "/Users/aayush/Downloads/jane street tiny tapeout/js-tp-omega/build/physical/final/nl/tt_um_ankitraj_interval.nl.v"
link_design tt_um_ankitraj_interval
read_spef "/Users/aayush/Downloads/jane street tiny tapeout/js-tp-omega/build/physical/final/spef/tt_um_ankitraj_interval.nom.spef"
read_sdc /tmp/omega-route.e6p5hr15/phase1d2/runs/bridge360/13-openroad-stapostpnr/nom_slow_1p08V_125C/resolved.sdc
puts "=== nom_slow_1p08V_125C BASELINE (5% derate, 0.250ns unc) ==="
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
puts "=== nom_slow_1p08V_125C 0.100ns HOLD UNC (5% derate) ==="
set_clock_uncertainty -hold 0.100 [get_clocks {clk}]
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
exit

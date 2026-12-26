# SPDX-License-Identifier: Apache-2.0
source [file join [file dirname [info script]] load_model.tcl]
report_checks -path_delay max -fields {net capacitance slew} -digits 4 > $::env(STEP_DIR)/before.rpt
global_route -start_incremental
repair_timing -setup -setup_margin 0.15 -max_iterations 300 -skip_pin_swap -skip_buffer_removal -skip_size_down -verbose
repair_timing -hold -hold_margin 0.10 -verbose
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
global_route -end_incremental -congestion_iterations $::env(GRT_OVERFLOW_ITERS) -verbose
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min
repair_antennas sg13cmos5l_antennanp -iterations 3 -ratio_margin 10
unset_dont_touch_objects
estimate_parasitics -global_routing
check_placement -verbose
check_antennas
report_worst_slack -max
report_worst_slack -min
report_check_types -max_slew -max_fanout -max_capacitance -violators
report_checks -path_delay max -fields {net capacitance slew} -digits 4 > $::env(STEP_DIR)/after.rpt
write_views

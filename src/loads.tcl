# SPDX-License-Identifier: Apache-2.0
source [file join [file dirname [info script]] load_model.tcl]
for {set pass 0} {$pass<3} {incr pass} {
    global_route -start_incremental
    repair_design -max_wire_length 340 -slew_margin 10 -cap_margin 12 -verbose
    source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
    global_route -end_incremental -congestion_iterations $::env(GRT_OVERFLOW_ITERS) -verbose
    estimate_parasitics -global_routing
    report_worst_slack -max
    report_worst_slack -min
    write_db $::env(STEP_DIR)/loads$pass.odb
}
global_route -start_incremental
repair_timing -setup -setup_margin 0.55 -skip_buffer_removal -skip_gate_cloning -skip_size_down -max_iterations 1350 -verbose
write_db $::env(STEP_DIR)/setup.odb
repair_timing -hold -hold_margin 0.145 -verbose
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
global_route -end_incremental -congestion_iterations $::env(GRT_OVERFLOW_ITERS) -verbose
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min
report_check_types -max_slew -max_capacitance -max_fanout -violators
unset_dont_touch_objects
check_placement -verbose
write_views

# SPDX-License-Identifier: Apache-2.0
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl
read_current_odb
set_propagated_clock [all_clocks]
set_dont_touch_objects
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
source $::env(SCRIPTS_DIR)/openroad/common/set_routing_layers.tcl
source $::env(SCRIPTS_DIR)/openroad/common/set_layer_adjustments.tcl
set_macro_extension $::env(GRT_MACRO_EXTENSION)
set ::env(PL_OPTIMIZE_MIRRORING) 0
# Rebuilding every guide can add new antenna loads on unrelated nets.
# Keep the already checked wires and restrict changes to the affected cones.
for {set p 0} {$p<4} {incr p} {
    estimate_parasitics -global_routing
    global_route -start_incremental
    repair_design -verbose
    source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
    global_route -end_incremental -congestion_iterations $::env(GRT_OVERFLOW_ITERS) -verbose
    if {[check_antennas] == 0} {break}
    repair_antennas sg13cmos5l_antennanp -iterations 3 -ratio_margin 10
}
unset_dont_touch_objects
estimate_parasitics -global_routing
check_placement -verbose
write_views

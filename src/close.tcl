# SPDX-License-Identifier: Apache-2.0
# Run against the current ODB with LibreLane's cell libraries and wire model.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl
read_current_odb
set_propagated_clock [all_clocks]
set_dont_touch_objects
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
estimate_parasitics -global_routing
# Resolve excessive loads before optimizing critical paths. Do not let the
# setup pass remove those buffers again. Keep the timing constraints intact.
for {set pass 0} {$pass < 3} {incr pass} {
    puts "Omega load repair pass $pass"
    repair_design -slew_margin 10 -cap_margin 8 -verbose
    source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
    source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
    estimate_parasitics -global_routing
}
repair_timing -setup -setup_margin 0.75 -skip_buffer_removal -skip_gate_cloning -skip_size_down -verbose
repair_timing -hold -hold_margin 0.135 -verbose
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
estimate_parasitics -global_routing
repair_design -slew_margin 5 -cap_margin 5 -verbose
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
unset_dont_touch_objects
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
estimate_parasitics -global_routing
write_views

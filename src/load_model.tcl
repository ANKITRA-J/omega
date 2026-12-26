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
# Estimate only. Use measured loads on this floorplan to guide resizing.
foreach layer {Metal2 Metal3 Metal4} {
    set_layer_rc -layer $layer -resistance 0.000515 -capacitance 0.000210
}
set_wire_rc -signal -layer Metal3
report_layer_rc
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min

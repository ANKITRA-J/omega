# SPDX-License-Identifier: Apache-2.0
source [file join [file dirname [info script]] load_model.tcl]
global_route -start_incremental
set rpt $::env(STEP_DIR)/input-slew.rpt
report_check_types -max_slew -violators -no_line_splits > $rpt
set fd [open $rpt r]
set count 0
while {[gets $fd line]>=0} {
    if {[regexp {^((imem[0-3]|trace_mem)/A_[^ ]+) +.*VIOLATED} $line _ pin]} {
        puts "Inserting dedicated memory driver on $pin"
        set block [ord::get_db_block]
        set sink [$block findITerm $pin]
        set loc {}
        foreach term [[$sink getNet] getITerms] {
            if {[$term getIoType] ne "OUTPUT"} {continue}
            lassign [$term getAvgXY] ok x y
            if {!$ok} {error "Missing driver position for $pin"}
            set scale [expr {1.0/[$block getDbUnitsPerMicron]}]
            set loc [list [expr {$x*$scale}] [expr {$y*$scale}]]
        }
        if {![llength $loc]} {error "Missing driver for $pin"}
        incr count
        insert_buffer -location $loc -buffer_name omega_sram_buf$count -net_name omega_sram_net$count -buffer_cell sg13cmos5l_buf_4 -load_pins [list $pin]
        lassign [$sink getAvgXY] valid sx sy
        set found 0
        foreach term [[$sink getNet] getITerms] {
            if {[$term getIoType] ne "OUTPUT"} {continue}
            set inst [$term getInst]
            if {![string match "omega_sram_buf*" [$inst getName]]} {error "Driver missing on $pin"}
            # Keep the long branch off the delay element.
            $inst setLocation [expr {(4*$x+$sx)/5}] [expr {(4*$y+$sy)/5}]
            $inst setPlacementStatus PLACED
            puts "Moved [$inst getName] to [$inst getLocation] near $x $y"
            set found 1
        }
        if {!$valid || !$found} {error "Bad SRAM location for $pin"}
    }
}
close $fd
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
global_route -end_incremental -congestion_iterations $::env(GRT_OVERFLOW_ITERS) -verbose
estimate_parasitics -global_routing
report_check_types -max_slew -max_fanout -max_capacitance -violators
report_worst_slack -max
report_worst_slack -min
global_route -start_incremental
repair_timing -setup -setup_margin 0.32 -max_iterations 350 -skip_buffer_removal -skip_gate_cloning -skip_size_down -verbose
repair_timing -hold -hold_margin 0.125 -verbose
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
global_route -end_incremental -congestion_iterations $::env(GRT_OVERFLOW_ITERS) -verbose
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min
report_check_types -max_slew -max_fanout -max_capacitance -violators
unset_dont_touch_objects
check_placement -verbose
write_views

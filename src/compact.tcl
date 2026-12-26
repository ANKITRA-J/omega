# SPDX-License-Identifier: Apache-2.0
source [file join [file dirname [info script]] load_model.tcl]
report_checks -path_delay max -fields {net capacitance slew} -digits 4 > $::env(STEP_DIR)/before.rpt
# Some incremental repairs create strings of close, single-fanout repeaters.
# Collapse only internal stages. Keep both endpoints and all branch points.
proc local_neighbor {inst port} {
    set term [$inst findITerm $port]
    set net [$term getNet]
    if {[$net getSigType] ne "SIGNAL" || [llength [$net getBTerms]] || [llength [$net getITerms]] != 2} {return ""}
    lassign [$inst getLocation] x y
    foreach it [$net getITerms] {
        set other [$it getInst]
        if {[$other getName] eq [$inst getName]} {continue}
        if {![string match "rebuffer*" [$other getName]]} {continue}
        if {![string match "sg13cmos5l_buf_*" [[$other getMaster] getName]]} {continue}
        lassign [$other getLocation] u v
        if {abs($u-$x)+abs($v-$y) <= 36*[[ord::get_db_block] getDbUnitsPerMicron]} {
            return [$other getName]
        }
    }
    return ""
}
set drop {}
foreach inst [[ord::get_db_block] getInsts] {
    if {![string match "rebuffer*" [$inst getName]]} {continue}
    if {![string match "sg13cmos5l_buf_*" [[$inst getMaster] getName]]} {continue}
    set prev [local_neighbor $inst A]
    set next [local_neighbor $inst X]
    # Never join two consecutive nets in the same incremental pass.
    if {$prev ne "" && $next ne "" && $prev ni $drop && $next ni $drop} {
        lappend drop [$inst getName]
    }
}
puts "Found [llength $drop] internal repeaters"
global_route -start_incremental
if {[llength $drop]} {
    if {[llength [get_cells $drop]] != [llength $drop]} {error "Incomplete buffer selection"}
    remove_buffers {*}$drop
}
global_route -end_incremental -congestion_iterations $::env(GRT_OVERFLOW_ITERS) -verbose
estimate_parasitics -global_routing
report_check_types -max_slew -max_fanout -max_capacitance -violators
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

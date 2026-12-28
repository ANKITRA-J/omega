set target [lindex $argv 0]
set part "xc7a35tcsg324-1"
set outdir "out_${target}"
file mkdir $outdir

set src_files [list src/codec.v src/guard.v src/engine.v src/fabric.v src/host.v src/project.v]
switch $target {
    arty_link {
        set top "omega_arty_link"
        set vfiles [list rtl/arty_link_60.v rtl/arty_clock.v rtl/sram.v]
        set xdc_file "xdc/arty_link.xdc"
    }
    arty_veto {
        set top "omega_arty_veto"
        set vfiles [list rtl/arty_veto_60.v rtl/arty_clock.v rtl/sram.v]
        set xdc_file "xdc/arty_link.xdc"
    }
    default { exit 1 }
}

foreach f [concat $src_files $vfiles] { read_verilog $f }
read_xdc $xdc_file
synth_design -top $top -part $part -include_dirs src -directive PerformanceOptimized
opt_design -directive Explore
place_design -directive ExtraTimingOpt
phys_opt_design -directive AggressiveExplore
route_design -directive AggressiveExplore
phys_opt_design -directive AggressiveExplore

report_timing_summary -delay_type max -max_paths 5 -file "$outdir/timing_setup.rpt"
report_timing_summary -delay_type min -max_paths 5 -file "$outdir/timing_hold.rpt"
report_utilization -file "$outdir/utilization.rpt"

set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -hold]]
set fmax [expr {1000.0 / (16.666667 - $wns)}]
puts [format "FMAX_EST %s %.2f MHz (period %.3f ns, WNS=%.3f ns, WHS=%.3f ns)" $target $fmax [expr {16.666667 - $wns}] $wns $whs]
puts "RESULT $target PART=$part WNS_ns=$wns WHS_ns=$whs"
if {$wns >= 0.0 && $whs >= 0.0} { puts "TIMING_PASS $target 60MHz" } else { puts "TIMING_FAIL $target 60MHz WNS=$wns WHS=$whs" }
if {[catch {write_bitstream -force "$outdir/${target}_60mhz.bit"} err]} {
    puts "BITSTREAM_ERR $target $err"
} else {
    puts "BITSTREAM_OK $outdir/${target}_60mhz.bit"
}
exit

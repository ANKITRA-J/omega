# SPDX-License-Identifier: Apache-2.0
source [file join [file dirname [info script]] load_model.tcl]
check_placement -verbose
check_antennas
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
report_checks -path_delay max -fields {net capacitance slew} -digits 4 > $::env(STEP_DIR)/setup.rpt
report_checks -path_delay min -fields {net capacitance slew} -digits 4 > $::env(STEP_DIR)/hold.rpt
report_check_types -max_slew -max_fanout -max_capacitance -violators -no_line_splits > $::env(STEP_DIR)/electrical.rpt
report_check_types -max_delay -min_delay -violators -no_line_splits > $::env(STEP_DIR)/timing.rpt
unset_dont_touch_objects
write_views

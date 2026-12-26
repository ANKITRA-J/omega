# Period source on P2. Timestamp successive rising edges.
wait 2 1 16
next: seek 2 0 16
wait 2 1 16
put 1 interval rx
jmp next

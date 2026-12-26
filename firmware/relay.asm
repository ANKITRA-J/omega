# Period tokens from any lane become half-widths on P3.
next: get
adapt 1
reject
anchor
pin 3 high
tick p
pin 3 low
jmp next

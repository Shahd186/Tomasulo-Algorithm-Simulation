# CALL jumps from 0 to 4. RET returns to 1. BEQ skips the function on exit.
CALL 3
STORE R2, 12(R0)
LOAD R3, 12(R0)
BEQ R0, R0, 2
NOR R2, R0, R0
RET

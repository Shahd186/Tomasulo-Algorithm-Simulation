# Sum five words and store the answer at address 3.
LOAD R3, 0(R0)
LOAD R4, 1(R0)
LOAD R5, 2(R0)
ADD R2, R0, R0
BEQ R4, R0, 5
LOAD R6, 0(R5)
ADD R2, R2, R6
ADD R5, R5, R3
SUB R4, R4, R3
BEQ R0, R0, -6
STORE R2, 3(R0)

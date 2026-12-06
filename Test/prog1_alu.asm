# Long MUL holds the ROB head. Later operations exercise RAW, WAR and WAW.
MUL R1, R0, R0
ADD R2, R0, R0
SUB R3, R0, R2
NOR R4, R0, R0
LOAD R5, 10(R0)
LOAD R6, 11(R0)
NOR R2, R0, R0
ADD R3, R5, R6
ADD R7, R2, R3
SUB R6, R7, R5
ADD R1, R7, R2

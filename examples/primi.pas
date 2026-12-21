PROGRAM PRIMI;
{ I numeri primi fino a 2000 con il crivello di Eratostene. }
CONST N = 2000;
VAR P: PACKED ARRAY [2..N] OF BOOLEAN;
    I, J, K: INTEGER;
BEGIN
  FOR I := 2 TO N DO P[I] := TRUE;
  I := 2;
  WHILE I * I <= N DO
  BEGIN
    IF P[I] THEN
    BEGIN
      J := I * I;
      WHILE J <= N DO BEGIN P[J] := FALSE; J := J + I END
    END;
    I := I + 1
  END;
  K := 0;
  FOR I := 2 TO N DO
    IF P[I] THEN
    BEGIN
      WRITE(I:5);
      K := K + 1;
      IF K MOD 8 = 0 THEN WRITELN
    END;
  WRITELN;
  WRITELN(K, ' NUMERI PRIMI FINO A ', N)
END.

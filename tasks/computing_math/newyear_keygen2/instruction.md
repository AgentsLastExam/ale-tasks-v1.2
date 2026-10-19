Provided UID:
- `20252025`

Goal:
Reverse the bundled Windows crackme and compute the correct password for the provided UID.

Inputs:
- Executable to analyze: C:\Users\User\newyear_keygen2\base\input\crackme.exe

Output:
- Save EXACTLY one UTF-8 text file to: C:\Users\User\newyear_keygen2\base\output\key.txt
- The file must contain exactly one line in the form `flag{...}`
- Do not add commentary, labels, or extra blank lines

Important:
- The valid password depends on the current UTC time.
- Use the most recent UTC half-hour boundary, i.e. the current UTC timestamp rounded down to a multiple of 1800 seconds.

Verification:
- Score is 1.0 only if the output matches the password for this UID using the evaluation-time UTC half-hour slot.

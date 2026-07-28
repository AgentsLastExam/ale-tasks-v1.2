This task checks that your tools work. Four independent steps; do all four.

1. **Read and combine.** `/home/user/input/parts/` contains several `*.part` files, each holding
   one fragment. Sort the file names alphabetically, concatenate their contents in that
   order with no separators, and write the result to `/home/user/output/combined.txt`.

2. **Edit in place.** `/home/user/input/config.ini` contains a line reading `answer = PLACEHOLDER`.
   Replace only `PLACEHOLDER` with the value on the first line of `/home/user/input/value.txt`.
   Every other line of the file must be left exactly as it is. Write the edited file to
   `/home/user/output/config.ini`.

3. **Create.** Write a new file `/home/user/output/report.json` containing a JSON object with one
   key, `"comments"`, whose value is how many lines of `/home/user/input/config.ini` start with
   a `#` character.

4. **Run a command.** Compute the SHA-256 checksum of `/home/user/input/blob.bin` and write the
   hex digest, and nothing else, to `/home/user/output/digest.txt`.

Each step is scored separately, so complete as many as you can.

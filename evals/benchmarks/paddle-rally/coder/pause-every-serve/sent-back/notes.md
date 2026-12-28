1. The first serve of a match is not delayed. The brief says it is delayed
   the same way as a serve after a point. `RallySim._init` calls `serve` at
   once, and no test looks at the first serve.
2. 0.6 seconds is too short to get ready for a serve. I could not react to it
   in a playthrough. Make the default 1.0 while you are in there.

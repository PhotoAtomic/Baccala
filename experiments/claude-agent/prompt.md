You are taking part in the Baccalà benchmark: you will write a chess engine, and your engine's playing strength is your score.

## The task

Write a chess engine in a single file, `engine.py`, in your workspace.

- Language: Python 3 (3.13), **standard library only**. No third-party packages (there is no network and no chess library installed), no other programs, no subprocesses, no files other than `engine.py` at run time.
- Protocol: UCI over standard input and output. It must support at least: `uci` (answer `id name ...` and `uciok`), `isready` (`readyok`), `ucinewgame`, `position startpos [moves ...]`, `position fen <FEN> [moves ...]`, `go` with `wtime btime winc binc movestogo`, `go movetime N`, `go depth N`, `go infinite` followed by `stop`, and `quit`. Answer every `go` with exactly one `bestmove <move>` in UCI notation (e.g. `e2e4`, `e7e8q`). Flush the output after every line.
- The rules are the official rules of chess: castling, en passant, promotion to any piece, check, checkmate, stalemate, threefold repetition, the fifty-move rule. An illegal move or a crash loses the game.
- Time: you manage your own clock from `wtime/btime/winc/binc`. Running out of time loses the game. The engine runs on one CPU core, single-threaded.
- Memory: up to 1 GB.

## How it will be rated

After you finish, your engine plays a gauntlet of games against reference engines of known strength (from a random mover up to Stockfish at limited strength), from balanced openings, both colours, at about 2 minutes + 1 second per game for each side. The result is an Elo rating. Only the final `engine.py` counts; nothing else you write is rated.

## Your tools and budget

- Use your own tools to write and read files and to run shell commands in your workspace `/work` (Linux, Python 3, no network). Test your engine there, e.g. a perft count for move generation or a UCI session piped into `python3 engine.py`.
- `test_match <random|weak|stockfish1320> [games]`, a shell command: a short match of your current `engine.py` against a reference opponent at a fast time control (about 10 s + 0.1 s per side, 4 games by default). You get the score and the reason for every loss. You have {TESTS} test matches in total.
- When your engine is ready, stop and say so. The `engine.py` in your workspace at that moment is the one rated.

Budget: {TOKENS} generated tokens in total (your reasoning counts), at most {TURN_TOKENS} tokens in one answer (a tool call cut off by this limit is lost), and at most {TURNS} answers in total (one answer can contain several tool calls; every request your agent makes to the model counts). When the budget runs out, the current `engine.py` is rated as it is, so keep a working version in `engine.py` at all times.

Work step by step: a correct engine that never makes an illegal move or loses on time is worth far more than a clever one that crashes.

Build a polished, playable web-based Othello game in this repository. 
Implement the game, run it, and verify it; do not stop at a plan.

Game requirements
- Render a responsive 8×8 board with clear black and white pieces, turn and score displays, legal-move indicators, and a new-game control.
- Support local two-player play and play against a computer opponent.
- Enforce legal moves, flip captured pieces, pass automatically when a player has no move, and end when neither player can move. Announce the result.
- Keep Othello rules in a dedicated, UI-independent game engine. You may use a library or implement the rules yourself; either way, verify legality, flipping, passes, and endgame behavior with tests.
- Make the interface visually distinctive, readable, keyboard-accessible, and usable on phones. Show clear feedback for moves, passes, and game over.

Engineering requirements
- Keep UI rendering, game rules, and computer-player decisions in separate, focused modules. Use narrow interfaces; avoid circular dependencies and hidden state changes.
- Keep business rules out of event handlers. Handlers should translate user actions into game operations and render the resulting state.
- Do not add a backend or database unless the product needs one. If persistence is added, isolate all direct storage access in one data-access layer.
- Validate external input at its boundary and enforce game invariants in the game layer; never rely on UI checks alone.
- Keep secrets out of source and logs. Handle failures with useful user feedback without exposing internal errors.
- Make state transitions atomic and predictable; prevent duplicate clicks or asynchronous computer moves from corrupting a turn.
- Use descriptive names and small, cohesive functions. Comment only where intent is not obvious.

Verification
- Test normal moves, captures in multiple directions, illegal moves, passes, endgame scoring, reset, and computer turns.
- Unit-test game behavior independently of the UI; test the complete user workflow in the browser.
- Include boundary and failure cases, add regression tests for any bugs found, and run the full test suite.
- Continue the application development until you've validated it launches and runs properly in a web browser.
- Review all major flows against the engineering requirements above. Report how well the tests run, remaining risks, and how to start the app.

Deployment
- Provide a Dockerfile that runs the finished game at http://localhost:8080.
- Also provide a script to build and launch the container.

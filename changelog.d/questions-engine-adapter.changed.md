- **The questions plugin asks a question engine of its own.** It hands every request to a
  `QuestionEngine` that takes and gives JSON, reads each answer as the protocol's
  document, and refuses an answer that breaks the protocol. cramera-bridge's question
  engine is adapted in `cramera_questions.bridge_engine`, imported only where it and
  krrood are installed, so the routes and their tests need no CRAM workspace.

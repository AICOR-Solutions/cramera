- **A stored run can be replayed cut to a time span.** The request to replay a run
  below `/api/plugins/stored-runs/replay` takes an optional `start` and `end`, in
  the simulated seconds of the run, so a demonstration can start at the attempt that
  succeeded. The cut is replayed into a bundle of its own, named after the run with
  the span at its end (`open_the_oven-12-from-10_5-to-20`), so the whole run and each
  cut are told apart; a span that ends before it starts is refused (#101).

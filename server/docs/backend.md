# Follow one trip through the backend

Run `uv run --locked python -m scripts.demo` from the `server/` directory. The demo
plans a fictional two-day trip for two travelers with a total budget of
₹18,000. It uses a temporary database and simulated provider responses.
The three states printed at the top are `choose_destination → review → complete`.

## Trace the request

1. **Start with the input.** [The demo](../scripts/demo.py) sends a message to
   [the trip API](../app/api/trips.py). In [the graph](../app/graph/workflow.py),
   `supervise` extracts details from the conversation. Structured input skips
   extraction. Both paths validate against [TravelRequest](../app/models/travel.py).
2. **Choose a destination.** The request has no destination, so
   [the supervisor](../app/agents/supervisor.py) ranks affordable options.
   The graph pauses. The demo closes the first app instance, opens the same
   SQLite database in a new instance and chooses option `0`, Goa.
3. **Research in parallel.** The [specialists](../app/agents/research.py)
   each write to a separate [state field](../app/graph/state.py). Each search
   adds pages to the current set. The model can ask a follow-up question.
   Python rejects results whose citations are missing from those pages.
4. **Build a draft.** The [planner](../app/agents/planner.py) waits for all
   three specialists. Gemini proposes a schedule using indices into their
   results. Python checks the indices, opening hours, connections and budget.
   In the report, day numbers start at 1. Visit index 0 points to the first
   item in `report.activities`.
5. **Review and approve.** The [reviewer](../app/agents/reviewer.py) sends
   a valid draft and excerpts to Gemini for a second assessment. Unresolved
   issues after the correction limit produce `needs_changes`. Only a traveler
   can approve a draft in `review`. Approval records the decision without
   making reservations.

## Check the demo budget

The [budget calculator](../app/models/budget.py) uses decimal amounts for the
whole group. The demo supplies a fictional exchange rate of ₹80 per US dollar.
The two travelers are already included in every line.

| Expense | Calculation | Low | High |
| --- | --- | ---: | ---: |
| Hotel | One night | ₹2,800 | ₹3,500 |
| Trains | Outbound and return | ₹3,000 | ₹4,400 |
| Exhibit | USD 6–8 × ₹80 | ₹480 | ₹640 |
| Food | ₹1,200 × 2 days | ₹2,400 | ₹2,400 |
| Extras | ₹350 × 2 days | ₹700 | ₹700 |
| **Total** | | **₹9,380** | **₹11,640** |

The planner compares ₹11,640 with the spending cap. An estimate that starts
below the cap and ends above it blocks approval. To explain a conversion,
inspect `report.budget.expenses` and match the original currency to a dated
entry in `report.budget.rates`.

## Resume or debug a saved trip

The [trip service](../app/services/trips.py) uses the trip ID to find a
conversation and the checkpoint to identify its version. Save the ID once.
Use a fresh checkpoint after every decision. A read never advances the graph.

| Symptom | What to check |
| --- | --- |
| HTTP 409 | Fetch the trip again. Check `actions` and use the latest `checkpoint`. If another request is running, let it finish. |
| HTTP 422 | Read `detail` for invalid input. A destination choice must index the current `options` array. |
| HTTP 503 | Check the two required keys in the [configuration template](../.env.example) and restart the app. |
| `needs_changes` | Read `issues`. Use `revise` with a message to reuse findings or supply a replacement trip to change the budget or dates. |
| `failed` | Check provider connectivity and quotas. Use `retry` if offered to continue from the saved work. This can incur new provider charges. |

To see why a revision did or did not repeat research, inspect `sections`
in `wait_for_user`. For example, a revision with `["activities"]` reruns
activity research and reuses accommodation and transport. The planner and
reviewer still check the resulting itinerary.

Run the [workflow tests](../tests/test_workflow.py) and
[boundary tests](../tests/test_boundaries.py) without calling external services.

```sh
uv run --locked python -m unittest tests.test_workflow tests.test_boundaries -v
```

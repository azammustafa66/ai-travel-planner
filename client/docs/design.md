# Client design brief

The first screen is the planner. A traveler should be able to request a trip
without knowing the destination, then compare suggestions and check the cost
before approving an itinerary.

## Layout and interactions

- At 1440×900, keep trip inputs and submission visible alongside a travel
  illustration. At 390×844, give inputs priority, with no sideways scrolling.
- Use a restrained travel-journal style with a legible serif heading, dark
  ink, a warm paper background and visible keyboard focus.
- The two request paths mirror [the API](../../server/app/api/trips.py).
  A traveler can enter trip details or describe the plan in their own words.
- Use the latest checkpoint for each decision. Show only actions offered by
  the server. The planner never makes reservations.

## What the user should see

| Trigger | Feedback and next action |
| --- | --- |
| No saved trips | Explain how to start a trip and offer a way back to the planner. |
| Research in progress | Identify the pending task and prevent duplicate submissions. |
| Network or validation error | Keep entered details, explain the issue and allow a retry. |
| Missing details or incomplete research | Show issues, preserve available information and offer the allowed decisions. |
| Draft ready | Show the schedule, group price range, caveats and sources before approval. |
| Trip approved | Mark the plan complete and allow the traveler to read it again. |
| Permissions | No browser permission prompt is needed. Provider credentials belong on the server. |

## Wandor adaptation

Use [MotionSites Wandor](https://motionsites.ai/?prompt=ai-trip-planner) as the
reference for a centered headline, translucent planner and warm illustrated
landmarks. Keep the structured form and free text equally accessible. Use a
local illustration, dark controls, and a short React Bits reveal on the
planner and each new trip snapshot. Skip reveals with reduced motion.
Keep trip history, sample and help accessible without an account.

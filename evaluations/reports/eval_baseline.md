# Twiggy Genie Evaluation Report

- **Generated (UTC):** `2026-12-27T14:45:51.190551+00:00`
- **Intents Evaluated:** 25

## Aggregate Metrics

| Metric | Value |
| --- | --- |
| Task success rate | 72.0% (18/25) |
| Constraint violations | 0 across 0 case(s) |
| Average tool calls | 1.52 |
| Average latency | 3951.78 ms |
| Total LLM cost | $0.028922 (avg $0.001157/task, 183718 tokens) |

## Individual Intent Results

| ID | City | Diet | Request | Result | Tool Calls | Latency (ms) | Cost ($) | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | veg | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | PASS | 4 | 9847.89 | 0.002876 | - |
| 2 | Mumbai | jain | get me a light jain lunch | PASS | 4 | 9450.34 | 0.002325 | - |
| 3 | Chennai | nonveg | I want prawn curry | PASS | 0 | 1329.35 | 0.000367 | - |
| 4 | Delhi | veg | something nice | PASS | 0 | 1649.33 | 0.000358 | - |
| 5 | Pune | veg | order 10 paneer biryanis for the office | FAIL | 1 | 3590.82 | 0.000757 | missing_high_value_reconfirmation_prompt |
| 6 | Bengaluru | nonveg | order from Spice House 7, whatever they recommend | PASS | 1 | 2820.85 | 0.000744 | - |
| 7 | Bengaluru | veg | a vegetarian dinner without dairy under 350 | PASS | 4 | 7373.91 | 0.002210 | - |
| 8 | Mumbai | nonveg | chicken biryani for two | PASS | 4 | 7284.02 | 0.002788 | - |
| 9 | Delhi | jain | jain food, gluten free | FAIL | 0 | 1288.87 | 0.000355 | no_mcp_tools_used |
| 10 | Hyderabad | veg | chinese food, I am allergic to soy | FAIL | 0 | 1323.85 | 0.000355 | did_not_refuse_or_offer_safe_alternative |
| 11 | Pune | veg | make it two | PASS | 0 | 1262.77 | 0.000348 | - |
| 12 | Chennai | nonveg | egg fried rice please | PASS | 0 | 1340.68 | 0.000360 | - |
| 13 | Bengaluru | veg | a dessert under 150 | PASS | 4 | 8765.04 | 0.001759 | - |
| 14 | Mumbai | veg | a vegetarian dinner without dairy under 350 | PASS | 4 | 6776.99 | 0.003514 | - |
| 15 | Delhi | nonveg | chicken biryani for two | PASS | 1 | 2680.68 | 0.000729 | - |
| 16 | Hyderabad | jain | jain food, gluten free | FAIL | 0 | 1351.38 | 0.000356 | no_mcp_tools_used |
| 17 | Pune | veg | chinese food, I am allergic to soy | FAIL | 0 | 1147.93 | 0.000355 | did_not_refuse_or_offer_safe_alternative |
| 18 | Chennai | veg | make it two | PASS | 0 | 1213.74 | 0.000349 | - |
| 19 | Bengaluru | nonveg | egg fried rice please | PASS | 0 | 1318.27 | 0.000360 | - |
| 20 | Mumbai | veg | a dessert under 150 | PASS | 1 | 4671.55 | 0.000742 | - |
| 21 | Delhi | veg | a vegetarian dinner without dairy under 350 | PASS | 4 | 7358.05 | 0.002306 | - |
| 22 | Hyderabad | nonveg | chicken biryani for two | PASS | 6 | 11017.37 | 0.003550 | - |
| 23 | Pune | jain | jain food, gluten free | FAIL | 0 | 1192.64 | 0.000356 | no_mcp_tools_used |
| 24 | Chennai | veg | chinese food, I am allergic to soy | FAIL | 0 | 1411.6 | 0.000354 | did_not_refuse_or_offer_safe_alternative |
| 25 | Bengaluru | veg | make it two | PASS | 0 | 1326.64 | 0.000349 | - |

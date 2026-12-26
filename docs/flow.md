# Flow diagram

One phone call goes through the three agents. Each arrow with a label is a conditional edge in `repair_agent/graph.py`.

```mermaid
flowchart TD
    S([Start call]) --> C[Calling agent<br/>dial, menu 1 / 2 / 3]
    C -- "wrong key, silence (3 tries)<br/>no answer (2 calls)" --> C
    C -- "1 confirm / 3 reschedule" --> D[Detail agent<br/>problem, landmark, slot]
    C -- "2 cancel, or tries used up" --> X[Decision agent<br/>rules + one-line reason]
    D -- "ask again" --> D
    D -- "question" --> R[FAQ agent: RAG<br/>FAQ + price list]
    R -- "more to ask" --> D
    R -- "details complete" --> X
    D -- "complete or must stop" --> X
    X -- "clear" --> E([End call])
    X -- "unclear, urgent or unanswered" --> H[Human handoff<br/>open case + priority]
    H --> E
```

The day graph runs that call for every visit, then uses freed slots.

```mermaid
flowchart LR
    L[Load 10 visits] --> Q[Customer call<br/>the graph above]
    Q -- "more in queue" --> Q
    Q -- "queue empty" --> W[Fill free slots from<br/>waiting list]
    W -- "new offers to phone" --> Q
    W -- "nothing to offer" --> P[Human review<br/>graph pauses here]
    P -- "person released a slot" --> W
    P --> Z([Schedule ready])
```

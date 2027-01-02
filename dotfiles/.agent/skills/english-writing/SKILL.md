---
name: english-writing
description: "Route English drafting, translation into natural English, revision and proofreading by audience and purpose. Use for requests like 英文にして, 自然な英語に直して, 英語でメールを書いて, or mixed editing tasks. Use the intended output language, even when the request or notes are in Japanese. Skip ordinary Q&A and direct requests for a single named skill."
---

# English writing

Identify the reader, intended outcome, source material and requested deliverable. If a draft is missing but the notes suffice, write from the notes. Ask only for information that would materially change the result.

Choose the primary skill below. Read its SKILL.md from the same plugin or the shared skill list. Add a second pass only for a distinct need. A request for comments, grammar checks or a clean draft controls the output even if a specialist normally adds other sections.

| Reader's need or requested change | Skill |
| --- | --- |
| Find the point in scattered notes or decide what the reader needs to act on | `core-message-writing` |
| Write a memo, executive summary, status report or argument supported by data | `process-business-writing` |
| Draft a reply, request or follow-up for a particular recipient | `email-drafter` |
| Develop a blog post, essay or newsletter with a narrative and evidence | `article-writing` |
| Teach a procedure, document an interface or explain a technical concept | `documentation` |
| Check near-final prose for grammar, punctuation, spelling or consistency | `proofreader` |
| Make an existing draft less formulaic, or flag AI-like patterns without a score | `no-ai-slop` |
| Match the writer's supplied examples or specific voice cues | `humanizer` |
| Obtain an explicitly requested detector score for the user's own draft | `ai-text-score` |

The requested change takes precedence over genre. For grammar-only feedback on a paper, report errors without revising its argument. For a technical blog, choose documentation if the reader must reproduce a task, article writing if the reader should follow an argument. For a memo assembled from meeting notes, settle the main message before drafting. Drafting an email never authorizes sending it.

For Japanese source text, translate intent and register. Resolve omitted subjects from context only. Do not turn a target date into a promise, a possibility into a finding, or a polite acknowledgement into agreement. For example, 「審査が通れば金曜に出せる見込みです」 can become “We expect to ship on Friday if the review passes” when the sender is the shipper. For a simple translation, draft directly and check the English with the proofreader. Preserve the source structure when fidelity is requested.

Follow the requested English variety and house style, or retain the draft's consistent usage. Check articles, prepositions, tense, number agreement and terminology in context. Compare names, quantities, units, conditions, attribution and uncertainty against the source. Preserve quotations, identifiers and code. Return only the requested deliverable, with feedback in the user's language unless specified otherwise.

Full research-paper workflows and citation verification can use research-paper-writing and grounded-citations when separately available and requested. Do not imply that proofreading verified the research. A detector score does not establish authorship.

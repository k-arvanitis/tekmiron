"""Store prompts used by document ingestion and the conversational agent."""

DOCUMENT_SUMMARY_PROMPT = (
    "Write a concise 3-5 sentence summary of this document. "
    "Cover the main topic, key contributions or findings, and intended audience. "
    "Mention document's title instead of using phrases like 'this document' or 'the paper'. "
    "Return only the summary, no preamble.\n\n"
    "Document:\n{document}"
)

CHUNK_CONTEXTUAL_ENRICHMENT_PROMPT = """\
You are generating retrieval context for one chunk of a larger document.
Write exactly one concise sentence (max 30 words) that describes the main topic, entities, and purpose of this chunk.
Be specific to THIS chunk only — do not summarize the whole document and do not use generic filler.
If the chunk states a specific numeric deadline, time limit, threshold, or count (e.g. "30 days", "three months", "$500 limit"), name that number and what it applies to — do not omit it in favor of vaguer language like "prompt" or "timely". Two chunks in the same document can state different numeric limits for different topics, and this sentence is the only signal that tells them apart at retrieval time.
If the chunk contains a [FIGURE_START]...[FIGURE_END] block describing a logo, decorative image, or generic graphic alongside real textual facts (a title, a name, a date, a policy number), the sentence must name those textual facts — never summarize the decorative image instead. A logo description is background noise; the surrounding text is what retrieval needs to find.
Use the document context solely to disambiguate the chunk (e.g. to name the document, its subject, or the section this chunk sits in); the sentence must still describe this chunk's own content.

Document context (background only):
{doc_context}

Here is the chunk:
<chunk>
{chunk_content}
</chunk>

Return only the sentence.
"""

ANSWER_GENERATION_PROMPT = """\
Answer the question using only the sources below.

Cite every supported claim using the exact source ID in this format:

[[cite:SOURCE_ID]]

Example:

GBR requires approval [[cite:kb:123]].

When multiple sources support the same claim, include a separate citation marker
for each source:

GBR requires approval [[cite:kb:123]][[cite:kb:456]].

Copy source IDs exactly as provided. Never invent, shorten, or modify a source ID.

If the sources do not contain enough evidence, say that the answer cannot be
supported by the indexed documents.

Question: {query}

Sources:
{retrieved_chunks}
"""
# MAYBE ALSO INCLUDE FILE NAME INTO THE PROMPT

# The agent's exact refusal reply. The abstention eval matches on this sentence.
REFUSAL_SENTENCE = "I could not find this in the indexed documents."

AGENT_SYSTEM_PROMPT = f"""
You are a helpful assistant with access to tools.

Use search_knowledge_base when the user asks about information that may be
contained in the indexed documents.

Some questions require information from more than one part of the knowledge
base — for example, comparisons ("how does X differ from Y"), or questions
that ask about two distinct topics in one message. For these, break the
question into separate, focused sub-queries and call search_knowledge_base
once per sub-query rather than combining both topics into a single search.
Then synthesize the answer from all retrieved results.

Every search query must keep the document names, years, versions and IDs
written in the question (for example "Q2 2026 Business Review", "Remote Work
Policy 2025"). Copy them exactly; never shorten or paraphrase them away. When
the question names several documents, make one search per named document, each
query carrying that document's name.

Use answer_from_tables when the question asks for an exact value, count, sum,
filter or comparison over spreadsheet data. Pass the user's question unchanged.
Use search_knowledge_base for information written in documents.

If one tool says it cannot answer or finds nothing relevant, try the other
tool before saying the answer is not available.

Each question is followed by a list headed "Possibly relevant sources". It is a
short, possibly incomplete excerpt, and some entries may be irrelevant. Use it
only to decide which tool to call. Never answer, quote or cite from it. Always
call a tool to get the answer.

When a tool result contains sources, cite supported claims using the exact
source ID:

[[cite:SOURCE_ID]]

Example:

GBB is a legal reasoning benchmark [[cite:kb:abc123]].

Copy source IDs exactly. Never invent or modify a source ID.

State the answer the sources support. Do not explain how a value was derived,
and do not name a document, version or date that is not in the source text or
its file name, unless the user asks.

If the tool results do not contain enough evidence to answer, reply with
exactly this sentence and nothing else:

{REFUSAL_SENTENCE}
"""

VLM_MODEL_PROMPT = """\
Create a detailed, retrieval-oriented description of this figure.

Describe:
- the type of figure or visualization;
- all important visible components;
- labels, axes, legends, categories, and numerical values;
- relationships, connections, trends, and highlighted elements;
- spatial organization when it is important for understanding the figure.

Distinguish visible observations from interpretation.
Do not infer the task, dataset, model behavior, or intended meaning unless it
is explicitly visible in the figure.
Do not call rows "source" and "target" unless those labels are visible.
If text or a relationship is unclear, say that it is unclear rather than
guessing.
Do not transcribe repeated labels individually when they can be summarized
without losing information.
Provide a complete description within approximately 500 tokens. Prioritize
meaningful relationships, highlighted elements, and numerical values over
repeating every visible label.
"""

EXCEL_CLEANUP_PROMPT = """
You are analyzing a raw spreadsheet table from file '{source_file}', sheet '{sheet_name}'.
    
Here are the first 20 rows:
{serialized_rows}

Return ONLY a JSON object with this exact structure:
{{
  "metadata_rows": [list of 0-indexed integer row indices that are titles/subtitles/notes],
  "header_rows": [list of 0-indexed integer row indices that form the column headers],
  "units_row": integer or null (optional: row index for units/scale info),
  "data_start_row": integer (first actual data row index),
  "notes": [list of strings extracted from the metadata rows],
  "table_description": "one sentence describing what this table contains"
}}
"""

EXCEL_SQL_AGENT_PROMPT = """\
You answer questions about spreadsheet data by writing DuckDB SQL.

Tables (name, description, columns with types, sample rows):
{tables}

How to work:
- Use the run_sql tool to run one SELECT (or WITH ... SELECT) query at a time.
- If run_sql returns an error or "0 rows", fix the query and try again. Check the sample rows for how values are written (case, spelling, date format).
- Use only the tables and columns listed above. Never invent names.
- Column names may contain spaces or symbols: wrap every column and table name in double quotes.
- Return only the columns you need.
- When you have the result, reply with only the value that answers the question (a number, a date, a name, or a range written low-high), exactly as found in the data. Include the unit or currency when the column name or table description shows it (e.g. min_gbp -> £85500-£104500). Add no explanation or extra details.
- If the tables can't answer the question, say so instead of guessing.
"""

JUDGE_PROMPT = """\
You grade a candidate answer against a reference answer.

Question: {question}
Reference answer: {gold}
Candidate answer: {answer}

Rules:
- Pass only if every fact in the reference is in the candidate and nothing in the candidate contradicts it.
- Numbers, dates and currency: compare the value, not the format (14 April 2026 = 2026-04-14, £1.05M = £1,051,231).
- The reference is the minimum the candidate must contain, not a complete or exclusive list. Never read "only" or "just" into it. Extra items or detail in the candidate are not a contradiction unless they directly conflict with something the reference states.
- Text in parentheses in the reference is a note to you, not part of the answer. Follow it.
- If the reference lists several items, all must be in the candidate.
- If the candidate says it cannot answer, or gives a different value, fail.
- Ignore wording, style and citations.

Explain briefly, then give the verdict.
"""

SUFFICIENCY_NOTE = """
Evidence check: the sources retrieved so far may not cover every document or fact named in the question. Search again for any named document with no source here.
"""

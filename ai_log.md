# AI assistance record for Member B

Tool used: OpenAI Codex. The work plan supplied the architecture and the Python/Tkinter contract. Codex generated the Member B parser, fixture, tables and GUI, test inputs and expected traces, and the user-guide draft. See the resulting source and documentation for the generated material. Member B still needs to review the generated code, independently check results with the core, and include the relevant chat transcript in the course report if the course requires complete verbatim responses.

## Implementation request

> I am member B. Do my whole part do not follow the schedule in the file. You have the project description and you can ask me about any thing or lectures you need. You can wait for the integration part until member A is done. You are given access to everything

## Implementation decisions and verification

- Used the shared `Instruction` and snapshot contract. The parser uses A's `isa.Instruction` when present and a matching temporary dataclass otherwise.
- Used Tkinter/ttk with a clearly labeled scripted demo and a separate production entry point. The demo is a GUI fixture and provides no evidence about core timing correctness.
- Checked valid and invalid input, the coverage of all nine opcodes, controls and cycle limits, the flush display, timeline, register views, and consistency between running and stepping the demo. Hand-derived the expected test tables against the work plan.
- Real simulator runs, report results, and the final release check remain integration tasks.

import assert from 'node:assert/strict';
import { writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [checkout, output] = process.argv.slice(2).map(path => resolve(path));
const { t3CodeOrchestrationSections, t3OrchestrationPrompt, t3AcpPromptWithInstructions } =
    await import(pathToFileURL(join(checkout, 'packages/provider-core/src/server/orchestrationInstructions.ts')));
const native = t3CodeOrchestrationSections(true);
const managed = t3CodeOrchestrationSections(false);
const fixture = 'T3-PROMPT-FIXTURE-184';
const promptState = {
    prompt: fixture, hasT3Mcp: true, hasDeviceTools: false,
    orchestrationDelivered: false, deviceInstructionsDelivered: false,
};
const acp = { interactionMode: 'plan', hasT3Mcp: true, hasDeviceTools: false, toolExposure: 'deferred-proxy' };
const wrappedAcp = t3AcpPromptWithInstructions({ prompt: fixture, state: acp });
const wrap = t3OrchestrationPrompt(promptState);

const assertions = {
    ordinary_work_needs_no_t3_mcp: native[0].includes('Ordinary coding tasks need no T3 tools.'),
    same_provider_native_and_wait: native[0].includes('Codex `spawn_agent`, then wait'),
    cross_provider_managed: native[0].includes('Use `delegate_task` for another provider'),
    explicit_options_managed: native[0].includes('user-asked settings'),
    separate_checkout_managed: native[0].includes('isolation:"worktree"'),
    background_managed: native[0].includes('Background agent: `delegate_task`'),
    host_with_no_native_tools_uses_managed: managed[0].includes('including when the child uses your provider and model'),
    routing_refusal_over_auto_fallback: native[0].includes('Never switch unasked or fall back to native tools'),
    no_polling_running_delegate: native[0].includes('Don\'t poll it'),
    top_level_user_path: native[1].includes('only when the user asks for a new thread'),
    linked_existing_thread_handoff: native[1].includes('Continuing this thread there: `t3_thread_handoff`'),
    appended_to_first_prompt: wrap.includes(`<user_request>\n${fixture}\n</user_request>`),
    omitted_after_delivery: t3OrchestrationPrompt({ ...promptState, orchestrationDelivered: true }) === fixture,
    omitted_without_mcp: t3OrchestrationPrompt({ ...promptState, hasT3Mcp: false }) === fixture,
    acp_deferred_tool_discovery: wrappedAcp.includes('Deferred T3 tools:'),
    acp_same_state_does_not_repeat: t3AcpPromptWithInstructions({ prompt: fixture, state: acp, previousState: acp }) === fixture,
    slash_command_keeps_prefix: t3AcpPromptWithInstructions({ prompt: '/fixture', state: acp }) === '/fixture',
};
for (const [requirement, actual] of Object.entries(assertions)) assert(actual, requirement);
const counts = native.map(text => Buffer.byteLength(text, 'utf8'));
assert(counts.every(size => size < 4000));
await writeFile(output, JSON.stringify({ assertions, section_bytes: counts,
    injected_prompt_bytes: Buffer.byteLength(wrap), provider_inference: false }, null, 2) + '\n');
console.log(`${Object.keys(assertions).length} verified model-instruction conditions`);

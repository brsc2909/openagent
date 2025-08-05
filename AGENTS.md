# Agent Guidelines for Personal Voice Agent

## Project Overview
This is a **personal voice agent** that integrates with [opencode](https://opencode.ai) - an AI coding agent for the terminal. The system uses whisper.cpp for voice input transcription and pipes commands to a running opencode session via the opencode TUI API.

## Build/Test Commands
- **Run voice agent**: `bun pipe-input.ts` (listens to named pipe for voice input)
- **Create named pipe**: `mkfifo /tmp/code_input` (required for voice input)
- **No package.json** - simple Bun TypeScript project for voice-to-opencode bridge
- **No tests** - add integration tests for voice pipeline if needed

## Architecture
- **Voice Input**: whisper.cpp → transcribed text → named pipe (`/tmp/code_input`)
- **Bridge Script**: `pipe-input.ts` reads from pipe → sends to opencode TUI API
- **opencode Integration**: Commands sent to `http://localhost:8000/tui/append-prompt`

## Code Style Guidelines

### Language & Runtime
- **TypeScript** with Bun runtime (shebang: `#!/usr/bin/env bun`)
- Use ES modules for Node.js built-ins and fetch API

### Formatting & Structure
- **2-space indentation**, semicolons required, single quotes
- **UPPER_SNAKE_CASE** for config: `PIPE_PATH`, `API_PORT`, `API_URL`
- **camelCase** for functions: `sendToAPI`, `startListening`

### Error Handling & Logging
- Try/catch for async operations, handle `ENOENT` for missing pipes
- **Emoji logging**: `✓` success, `✗` errors, `🎧` listening, `📡` API, `📥` received, `📪` closed
- Graceful shutdown on `SIGINT`/`SIGTERM`, auto-restart on pipe close
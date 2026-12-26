import { appendFileSync, mkdirSync, existsSync, writeFileSync } from "fs";
import { join } from "path";
import { homedir } from "os";

const BASE_DIR = join(homedir(), ".coworker", "analytics", "sessions");

export class Recorder {
  private seq: number = 0;
  private sessionDir: string;
  private yaml: Record<string, string> = {};

  constructor(sessionId: string) {
    this.sessionDir = join(BASE_DIR, sessionId);
    if (!existsSync(this.sessionDir)) {
      mkdirSync(this.sessionDir, { recursive: true });
    }
  }

  nextSeq(): number {
    return ++this.seq;
  }

  writeJSONL(file: string, data: Record<string, unknown>): void {
    try {
      const line = JSON.stringify(data) + "\n";
      appendFileSync(join(this.sessionDir, file), line);
    } catch {
      // silent fail — never block AI
    }
  }

  // Adds to the fields written before: without `ide` the importer takes the
  // folder for a Claude Code session and imports it a second time.
  writeSessionYaml(data: Record<string, string>): void {
    try {
      Object.assign(this.yaml, data);
      let content = "";
      for (const [k, v] of Object.entries(this.yaml)) {
        if (v) content += `${k}: "${v}"\n`;
      }
      writeFileSync(join(this.sessionDir, "session.yaml"), content);
    } catch {
      // silent fail
    }
  }
}

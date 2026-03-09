import { spawn } from 'child_process';
import path from 'path';

export interface WhisperProgress {
  progress: number;
  status: string;
}

export function runTranscription(
  audioPath: string,
  outputJsonPath: string,
  model: string = 'medium',
  language: string = 'en',
): Promise<void> {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(process.cwd(), 'scripts', 'transcribe.py');
    const proc = spawn('python', [
      scriptPath,
      audioPath,
      outputJsonPath,
      '--model', model,
      '--language', language,
    ]);

    let stderr = '';

    proc.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    proc.on('close', (code) => {
      if (code === 0) {
        resolve();
      } else {
        reject(new Error(`Whisper process exited with code ${code}: ${stderr}`));
      }
    });

    proc.on('error', (err) => {
      reject(err);
    });
  });
}

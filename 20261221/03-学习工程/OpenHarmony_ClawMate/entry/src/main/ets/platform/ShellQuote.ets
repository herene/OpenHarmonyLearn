// Quote one argv value for the device's POSIX shell. The shell is only used to
// start fixed commands such as aa/uitest; user or model text is always data.
export function shellQuote(value: string): string {
  if (value.indexOf('\0') >= 0) { throw new Error('命令参数包含非法空字符。'); }
  return "'" + value.replaceAll("'", "'\\''") + "'";
}

export function shellCommand(parts: string[]): string {
  let quoted: string[] = [];
  for (let part of parts) { quoted.push(shellQuote(part)); }
  return quoted.join(' ');
}

export function base64Command(parts: string[], base64Text: string): string {
  // Base64 only contains [A-Za-z0-9+/=], so the decoded bytes reach uitest as
  // one quoted argument without the device shell reinterpreting $, quotes,
  // spaces or newlines in the model/user text.
  if (!/^[A-Za-z0-9+/=]*$/.test(base64Text)) { throw new Error('文本编码无效。'); }
  return shellCommand(parts) + ' "$(printf %s ' + base64Text + " | base64 -d)\"";
}

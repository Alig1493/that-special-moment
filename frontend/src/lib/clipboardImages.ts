export function filesFromClipboard(data: DataTransfer | null): File[] {
  if (!data) return [];

  const files: File[] = [];
  for (const item of data.items) {
    if (item.kind !== "file" || !item.type.startsWith("image/")) continue;
    const file = item.getAsFile();
    if (!file) continue;

    const ext = item.type.split("/")[1]?.replace("jpeg", "jpg") ?? "png";
    const name =
      file.name && !/^image\.(png|jpe?g|gif|webp)$/i.test(file.name)
        ? file.name
        : `pasted-image-${Date.now()}-${files.length + 1}.${ext}`;
    files.push(file.name === name ? file : new File([file], name, { type: file.type }));
  }

  if (files.length === 0) {
    for (const file of data.files) {
      if (file.type.startsWith("image/")) files.push(file);
    }
  }

  return files;
}

export const PASTE_SHORTCUT =
  typeof navigator !== "undefined" && /Mac|iPhone|iPad/i.test(navigator.platform)
    ? "⌘V"
    : "Ctrl+V";

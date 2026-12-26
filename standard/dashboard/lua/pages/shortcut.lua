local function Shortcut(id, key, symbol, title)
  return Row { port=id, onClick=key, label=title, high=52, gap=12, px=16, radius=10, outline="border",
    Row {icon=symbol}, Text(title,"medium"), Space(), Text(">","muted") }
end

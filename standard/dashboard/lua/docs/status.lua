return function()
  return Row { port="status", gap=6, px=8, py=3, radius=11, outline="border",
    Column { selectBy="equal", tag="Done", wide=8, high=8, radius=4, fill="ink" },
    Column { selectBy="equal", tag="In review", wide=8, high=8, radius=4, fill="accent" },
    Column { selectBy="equal", tag="In progress", wide=8, high=8, radius=4, fill="paper", outline="accent" },
    Row {column=3} }
end

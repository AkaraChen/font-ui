return function()
  return Row { port="period", onClick="p", high=34, gap=7, px=11, radius=8, fill="ink",
    Row {icon=12},
    Row { above="380", hidden="monthFull", Text("Last month","inverse") },
    Row { above="380", visible="monthFull", Text("This month","inverse") },
    Row { hidden="monthFull", label="Show all: Last month" },
    Row { visible="monthFull", label="Show all: This month" } }
end

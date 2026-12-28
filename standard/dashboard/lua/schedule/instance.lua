-- Bind each template to the row reference, not its current ordinal on
-- screen. Tick labels and summaries join into their own collections.
return function(field, destination)
  local binding = "caption"
  if field == "-2" then binding = "summary"
  elseif field == "-3" then binding = "level" end
  local output = "children"
  if destination == "1" then output = "ticks"
  elseif destination == "2" then output = "layers" end
  return Column {item=output, Row {active=binding}}
end

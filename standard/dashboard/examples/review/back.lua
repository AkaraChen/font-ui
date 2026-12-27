-- Back exits Review to the dashboard, even if a report opened it.
-- All other routes keep their normal one-level history.
return function(prior)
  local stack = prior or "0"
  if string.sub(stack, 1, 1) == "V" then stack = "0"
  elseif #stack > 1 then stack = string.sub(stack, 2) end
  local signal = ""
  if #stack > 1 then signal = "Back" end
  return Column {channel="page", listen="r", initial=stack, label=stack,
    dataKey=string.sub(stack, 1, 1), tag=signal}
end

local n = 0
local function overflow()
  n = n+1
  overflow()
end
local function handler(msg)
  print("error at depth", n, msg)
  local v <close> = setmetatable({}, {__close=function(v) v[1]=87 end})
  return v
end
local st,obj = xpcall(overflow,handler)
print("unwound",n,st,type(obj),type(obj)=="string" and obj or obj[1])
assert(not st and type(obj)=="table" and obj[1]==87)

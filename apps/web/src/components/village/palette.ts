/** 건물마다 다른 파스텔 색. 목표 순서대로 돌려 쓴다 */
export const BUILDING_COLORS = [
  { wall: "#FFB8CC", roof: "#E0638B", trim: "#FFE3EC" },
  { wall: "#C9BCFF", roof: "#8A73E0", trim: "#EFEAFF" },
  { wall: "#FFCBA8", roof: "#E58A55", trim: "#FFF0E5" },
  { wall: "#A9DCFF", roof: "#4C9BD6", trim: "#E8F6FF" },
  { wall: "#A8E8CF", roof: "#3FA57F", trim: "#E2F7EE" },
] as const;

export const colorFor = (index: number) => BUILDING_COLORS[index % BUILDING_COLORS.length];

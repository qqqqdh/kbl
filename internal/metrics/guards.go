package metrics

import "math"

// SafeDiv는 0 나눗셈, NaN, Inf 발생을 방어하는 안전한 부동소수점 나눗셈 함수입니다.
func SafeDiv(numerator, denominator, fallback float64) float64 {
	if denominator == 0.0 || math.IsNaN(denominator) || math.IsInf(denominator, 0) {
		return fallback
	}
	res := numerator / denominator
	if math.IsNaN(res) || math.IsInf(res, 0) {
		return fallback
	}
	return res
}

// ClampMin은 값이 특정 하한선(예: 0.0) 미만으로 내려가지 않도록 클램핑합니다.
func ClampMin(val, min float64) float64 {
	if val < min {
		return min
	}
	return val
}


def calculate_range_score(value, minimum, maximum, tolerance):
    if minimum <= value <= maximum:
        return 100

    if value < minimum:
        distance = minimum - value
    else:
        distance = value - maximum

    return max(0, round(100 - (distance / tolerance * 100)))


def recommend_crops(soil_type, rainfall, temperature):

    crops = [
        {
            "name": "Rice",
            "rainfall": (1000, 2500),
            "temperature": (20, 35),
            "soil": ["Clay", "Loamy"],
            "reason": "Generally suited to warm conditions and high rainfall."
        },
        {
            "name": "Wheat",
            "rainfall": (300, 900),
            "temperature": (10, 25),
            "soil": ["Loamy", "Clay"],
            "reason": "Generally suited to cooler growing conditions."
        },
        {
            "name": "Maize",
            "rainfall": (500, 1000),
            "temperature": (18, 32),
            "soil": ["Loamy", "Sandy"],
            "reason": "Can grow in a range of moderate rainfall conditions."
        },
        {
            "name": "Cotton",
            "rainfall": (500, 1000),
            "temperature": (21, 35),
            "soil": ["Black", "Loamy"],
            "reason": "Generally suited to warm conditions and suitable drainage."
        },
        {
            "name": "Groundnut",
            "rainfall": (500, 1000),
            "temperature": (20, 30),
            "soil": ["Sandy", "Loamy"],
            "reason": "Generally prefers well-drained soil."
        },
        {
            "name": "Soybean",
            "rainfall": (600, 1000),
            "temperature": (20, 30),
            "soil": ["Black", "Loamy"],
            "reason": "Generally suited to moderate rainfall and warm conditions."
        },
        {
            "name": "Pearl Millet",
            "rainfall": (300, 700),
            "temperature": (25, 35),
            "soil": ["Sandy", "Loamy"],
            "reason": "A relatively drought-tolerant crop."
        },
        {
            "name": "Pulses",
            "rainfall": (400, 800),
            "temperature": (18, 30),
            "soil": ["Loamy", "Sandy"],
            "reason": "Many pulse varieties grow in moderate rainfall conditions."
        }
    ]

    results = []

    for crop in crops:

        rainfall_score = calculate_range_score(
            rainfall,
            crop["rainfall"][0],
            crop["rainfall"][1],
            1000
        )

        temperature_score = calculate_range_score(
            temperature,
            crop["temperature"][0],
            crop["temperature"][1],
            15
        )

        soil_score = 100 if soil_type == "Any" or soil_type in crop["soil"] else 50

        final_score = round(
            rainfall_score * 0.35 +
            temperature_score * 0.35 +
            soil_score * 0.30
        )

        if final_score >= 40:
            results.append({
                "name": crop["name"],
                "score": final_score,
                "reason": crop["reason"]
            })

    results.sort(key=lambda item: item["score"], reverse=True)

    return results[:5]

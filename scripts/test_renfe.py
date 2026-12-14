import io
import unittest
import zipfile
from datetime import date
from fgc import build, renfe_endpoint

class RenfeTest(unittest.TestCase):
    def test_exact_station(self):
        self.assertEqual(renfe_endpoint("Barcelona-Sants"), "barcelona")
        self.assertEqual(renfe_endpoint("MANRESA"), "manresa")
        self.assertIsNone(renfe_endpoint("Montcada i Reixac-Manresa"))
        self.assertIsNone(renfe_endpoint("Manresa-Baixador"))

    def test_padded_renfe_csv(self):
        tables = {
            "routes.txt": "route_id,route_short_name,route_type\nr , R4,2\n",
            "trips.txt": "route_id,service_id,trip_id\nr,d,a \nr,d,b \n",
            "stops.txt": "stop_id,stop_name\nm,Manresa\ns,Barcelona-Sants\n",
            "stop_times.txt": (
                "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                "a,06:00:00,06:00:00,m,1\na,07:30:00,07:30:00,s,2\n"
                "b,10:00:00,10:00:00,s,1\nb,11:30:00,11:30:00,m,2\n"
            ),
            "calendar.txt": (
                "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date \n"
                "d ,1,1,1,1,1,1,1,20261201,20261231 \n"
            ),
        }
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, content in tables.items():
                archive.writestr(name, content)
        result = build(buffer.getvalue(), date(2026, 12, 14), "renfe")
        today = [result["trips"][i] for i in result["days"]["2026-12-14"]]
        self.assertEqual(len(today), 2)
        self.assertEqual(
            {trip["direction"] for trip in today}, {"manresa-barcelona", "barcelona-manresa"}
        )

    def test_extract_segment_both_directions_exclude_buses(self):
        tables = {
            "routes.txt":"route_id,route_short_name,route_type\nr,R4,2\nbus,R4,3\n",
            "trips.txt":"route_id,service_id,trip_id\nr,d,a\nr,d,b\nbus,d,c\n",
            "stops.txt":"stop_id,stop_name\nm,Manresa\ns,Barcelona-Sants\nx,Montcada i Reixac-Manresa\ny,Sant Vicenç de Calders\n",
            "stop_times.txt":"trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                "a,06:00:00,06:00:00,m,1\na,07:00:00,07:01:00,x,2\na,07:30:00,07:31:00,s,3\na,08:15:00,08:15:00,y,4\n"
                "b,09:00:00,09:00:00,y,1\nb,10:00:00,10:01:00,s,2\nb,11:00:00,11:01:00,x,3\nb,11:30:00,11:30:00,m,4\n"
                "c,06:00:00,06:00:00,m,1\nc,07:30:00,07:30:00,s,2\n",
            "calendar.txt":"service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nd,1,1,1,1,1,1,1,20261201,20261231\n"
        }
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w") as archive:
            for name,content in tables.items():
                archive.writestr(name,content)
        result=build(buffer.getvalue(),date(2026,12,6),"renfe")
        trips=result["trips"]
        self.assertEqual(len(trips),2)
        forward=next(t for t in trips if t["direction"]=="manresa-barcelona")
        backward=next(t for t in trips if t["direction"]=="barcelona-manresa")
        self.assertEqual([s[0] for s in forward["stops"]],["Manresa","Montcada i Reixac-Manresa","Barcelona-Sants"])
        self.assertEqual(backward["stops"][0][2],10*3600+60)
        self.assertEqual(backward["stops"][-1][0],"Manresa")

if __name__=="__main__":
    unittest.main()

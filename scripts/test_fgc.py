import io
import unittest
import zipfile
from datetime import date
from fgc import build

class TimetableTest(unittest.TestCase):
    def test_calendar_exceptions_and_full_route(self):
        tables = {
            "routes.txt":"route_id,route_short_name\nr,R5\nx,R50\n",
            "trips.txt":"route_id,service_id,trip_id\nr,weekday,a\nr,weekend,b\nx,weekday,c\nr,weekday,short\n",
            "stops.txt":"stop_id,stop_name\np,Barcelona-Pl. Espanya\nm,Manresa-Baixador\ns,Abrera\n",
            "stop_times.txt":"trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                "a,06:00:00,06:00:00,p,1\na,07:00:00,07:01:00,s,2\na,07:30:00,07:30:00,m,3\n"
                "b,08:00:00,08:00:00,p,1\nb,09:30:00,09:30:00,m,2\n"
                "c,23:00:00,23:00:00,m,1\nc,24:20:00,24:20:00,p,2\n"
                "short,06:00:00,06:00:00,p,1\nshort,07:00:00,07:00:00,s,2\n",
            "calendar.txt":"service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                "weekday,1,1,1,1,1,0,0,20261201,20261231\nweekend,0,0,0,0,0,1,1,20261201,20261231\n",
            "calendar_dates.txt":"service_id,date,exception_type\nweekday,20261208,2\nweekend,20261208,1\n"
        }
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w") as archive:
            for name,content in tables.items():
                archive.writestr(name,content)
        result=build(buffer.getvalue(),date(2026,12,7))
        def lines(day):
            return [result["trips"][i] for i in result["days"][day]]
        self.assertEqual(len(lines("2026-12-07")),2)
        self.assertEqual(len(lines("2026-12-08")),1)
        self.assertEqual(lines("2026-12-08")[0]["stops"][0][2],8*3600)
        self.assertEqual(next(t for t in lines("2026-12-07") if t["line"]=="R50")["stops"][-1][1],24*3600+20*60)

if __name__=="__main__":
    unittest.main()

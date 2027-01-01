package org.telegram.snapgram;

import org.telegram.messenger.UserConfig;
import org.telegram.messenger.UserObject;
import org.telegram.tgnet.ConnectionsManager;
import org.telegram.tgnet.InputSerializedData;
import org.telegram.tgnet.OutputSerializedData;
import org.telegram.tgnet.TLObject;
import org.telegram.tgnet.TLRPC;
import org.telegram.tgnet.tl.TL_update;

import java.util.ArrayList;
import java.util.List;

/**
 * Calls {@code snapgram.nearby} and turns the reply into something a list can
 * show.
 *
 * <p>Nearby is our own method rather than {@code contacts.getLocated} because the
 * stock one has no stable layout across layers, and because the privacy rule is
 * ours: asking is the only thing that publishes your position, and the answer
 * never includes yourself.
 */
public final class SnapgramNearbyClient {

    /** Request wire format: ctor, flags, lat, lon. */
    public static class TL_snapgram_nearby extends TLObject {
        public static final int constructor = 0x5a17c0df;

        public double lat;
        public double lon;

        public TL_snapgram_nearby(double lat, double lon) {
            this.lat = lat;
            this.lon = lon;
        }

        @Override
        public TLObject deserializeResponse(InputSerializedData stream, int constructor, boolean exception) {
            return TLRPC.Updates.TLdeserialize(stream, constructor, exception);
        }

        @Override
        public void serializeToStream(OutputSerializedData stream) {
            stream.writeInt32(constructor);
            stream.writeInt32(0);
            stream.writeDouble(lat);
            stream.writeDouble(lon);
        }
    }

    public static class Person {
        public final String name;
        public final int distance;

        Person(String name, int distance) {
            this.name = name;
            this.distance = distance;
        }

        public String label() {
            return distance < 1000 ? name + "  \u00b7  " + distance + " m"
                    : name + "  \u00b7  " + (distance / 100) / 10f + " km";
        }
    }

    public interface Callback {
        void onNearby(List<Person> people, String error);
    }

    private SnapgramNearbyClient() {
    }

    public static void lookup(double lat, double lon, Callback callback) {
        int account = UserConfig.selectedAccount;
        ConnectionsManager.getInstance(account).sendRequest(
                new TL_snapgram_nearby(lat, lon),
                (response, error) -> {
                    if (error != null) {
                        callback.onNearby(new ArrayList<>(), error.text);
                        return;
                    }
                    callback.onNearby(read(response), null);
                });
    }

    private static List<Person> read(TLObject response) {
        List<Person> people = new ArrayList<>();
        if (!(response instanceof TLRPC.Updates)) {
            return people;
        }
        TLRPC.Updates updates = (TLRPC.Updates) response;
        for (TLRPC.Update update : updates.updates) {
            if (!(update instanceof TL_update.TL_updatePeerLocated)) {
                continue;
            }
            for (TLRPC.PeerLocated located : ((TL_update.TL_updatePeerLocated) update).peers) {
                if (!(located instanceof TLRPC.TL_peerLocated)) {
                    continue;
                }
                TLRPC.TL_peerLocated peer = (TLRPC.TL_peerLocated) located;
                if (peer.peer == null) {
                    continue;
                }
                long userId = peer.peer instanceof TLRPC.TL_peerUser
                        ? ((TLRPC.TL_peerUser) peer.peer).user_id : 0;
                people.add(new Person(nameOf(updates, userId), peer.distance));
            }
        }
        return people;
    }

    private static String nameOf(TLRPC.Updates updates, long userId) {
        for (TLRPC.User user : updates.users) {
            if (user.id == userId) {
                String name = UserObject.getUserName(user);
                return name == null || name.isEmpty() ? "#" + userId : name;
            }
        }
        return "#" + userId;
    }
}
